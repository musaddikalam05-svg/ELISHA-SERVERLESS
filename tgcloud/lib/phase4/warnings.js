import { db, kv } from 'sdk';
import { canManageGroupSettings, escapeHtml, getGroupSetting, isOwner, nowSec, setGroupSetting } from '../config.js';
import { botModerationRole, card, replyUser, resolveTarget } from './moderation.js';
import { canApplySettingsInput, enforceParentLock, NO_ACCESS_ALERT } from '../settings_rbac.js';
import { canModerate, member, moderate } from './moderation_shield.js';
import { answer, button, edit, fullName, groupMessage, markup, mention, send } from './shared.js';

const maxDefault = 5;
const bind = (chatId, userId) => ({ ':c': chatId, ':u': userId });
async function count(chatId, userId) {
  return (await db.get('SELECT warning_count FROM group_warnings WHERE chat_id=:c AND user_id=:u', bind(chatId, userId)))?.warning_count || 0;
}

export async function warningSettings(chatId) {
  const [rawLimit, rawPunishment, rawDuration] = await Promise.all([
    getGroupSetting(chatId, 'warn_limit', String(maxDefault)),
    getGroupSetting(chatId, 'warn_punishment', 'mute'),
    getGroupSetting(chatId, 'warn_duration_seconds', '0'),
  ]);
  return {
    limit: Math.max(1, Math.min(20, Number.parseInt(rawLimit, 10) || maxDefault)),
    punishment: ['off', 'kick', 'mute', 'ban'].includes(rawPunishment) ? rawPunishment : 'mute',
    duration: Math.max(0, Number.parseInt(rawDuration, 10) || 0),
  };
}

export async function saveWarningMute(chatId, userId, actor, duration, reason) {
  const current = await db.get('SELECT muted_by,native_lock FROM group_personal_mutes WHERE chat_id=:c AND user_id=:u', bind(chatId, userId));
  const mutedBy = current?.native_lock && await isOwner(current.muted_by) && !await isOwner(actor) ? current.muted_by : actor;
  const until = duration ? new Date((nowSec() + duration) * 1000).toISOString() : null;
  await db.run(`INSERT INTO group_personal_mutes (chat_id,user_id,muted_by,mute_until,mute_reason)
    VALUES (:c,:u,:a,:t,:r) ON CONFLICT(chat_id,user_id) DO UPDATE SET
    muted_by=excluded.muted_by,mute_until=excluded.mute_until,mute_reason=excluded.mute_reason`,
  { ...bind(chatId, userId), ':a': mutedBy ?? null, ':t': until, ':r': reason });
}

export async function enforceWarningMute(msg) {
  const record = await db.get('SELECT mute_until FROM group_personal_mutes WHERE chat_id=:c AND user_id=:u', bind(msg.chat.id, msg.from.id));
  return Boolean(record && (!record.mute_until || Date.parse(record.mute_until) > Date.now()));
}

export async function handleWarningCommand(msg, command, args = '') {
  if (!['warn', 'warns', 'unwarn'].includes(command) || !groupMessage(msg)) return false;
  const reply = (text, html = true) => send(msg, text, { reply: true, html });
  if (command !== 'warns' && !await isOwner(msg.from?.id)) {
    if (!await canModerate(msg)) return true;
    const role = await botModerationRole(msg.chat.id);
    if (!role) await reply("🙂‍↔️ I couldn't verify my moderation permissions.", false);
    else if (role.status !== 'administrator' || !role.can_restrict_members) await reply('🙂‍↔️ I need <b>Ban Users</b> permission to manage warnings.');
    if (role?.status !== 'administrator' || !role.can_restrict_members) return true;
  }
  const target = await resolveTarget(msg, args, true);
  if (!target) {
    await reply(`🙂‍↔️ Reply to the user's message and send <code>/${command}</code>.`);
    return true;
  }
  const chatId = msg.chat.id;
  const uid = target.id;
  const name = mention(uid, target.first_name || target.username || 'User');
  if (command === 'warns') {
    await reply(card('📋 <b>WARNING STATUS</b> 📋', [`👤 User: ${name}`, `⚠️ Warnings: <b>${await count(chatId, uid)}/5</b>`]));
    return true;
  }
  if (command === 'unwarn') {
    if (!await count(chatId, uid)) await reply(`✨ ${name} has no warnings.`, false);
    else {
      await db.run('UPDATE group_warnings SET warning_count=0,last_reason=\'\',updated_at=:t WHERE chat_id=:c AND user_id=:u', { ...bind(chatId, uid), ':t': nowSec() });
      await reply(`══════════════════════\n♡ 🌸 <b>WARNS CLEARED</b> 🌸 ♡\n｡ ✿ ｡ ✿ ｡ ✿ ｡\n══════════════════════\n\n👤 User: ${name}\n🛡 Cleared by: ${escapeHtml(fullName(msg.from))}\n⚠️ Warnings: <b>0/5</b>\n✨ Fresh start!\n\n══════════════════════`);
    }
    return true;
  }
  if (await isOwner(uid)) {
    await reply('🛡️ This user is protected from moderation.', false);
    return true;
  }
  const current = await member(chatId, uid);
  if (!current || ['administrator', 'creator'].includes(current.status)) {
    await reply(current ? '👑 Administrators and the group owner cannot be warned.' : "🙂‍↔️ I couldn't find that member in this group.", false);
    return true;
  }
  const { limit, punishment, duration } = await warningSettings(chatId);
  const reason = (replyUser(msg) ? args.trim() : args.trim().replace(/^\S+(?:\s+|$)/, '')).replace(/^(?:reason\s*[:-]?|[-:|]+)\s*/i, '').trim().slice(0, 240);
  const { rows: [row] } = await db.run(`INSERT INTO group_warnings (chat_id,user_id,warning_count,last_reason,updated_at)
    VALUES (:c,:u,1,:r,:t) ON CONFLICT(chat_id,user_id) DO UPDATE SET
    warning_count=warning_count+1,last_reason=excluded.last_reason,updated_at=excluded.updated_at
    WHERE warning_count<:limit RETURNING warning_count`, { ...bind(chatId, uid), ':r': reason, ':t': nowSec(), ':limit': limit });
  if (!row) {
    await reply(`⚠️ This user already has ${limit}/${limit} warnings.`, false);
    return true;
  }
  const lines = [`👤 User: ${name}`, `⚠️ Warnings: <b>${row.warning_count}/${limit}</b>`];
  if (row.warning_count >= limit) {
    if (punishment === 'off') lines.push('ℹ️ Status: <b>punishment OFF (warning only)</b>');
    else if (punishment === 'mute') {
      await saveWarningMute(chatId, uid, msg.from?.id, duration, reason || 'Max warnings reached');
      lines.push(duration ? `🔇 Status: <b>muted (${duration}s)</b>` : '🔇 Status: <b>personally muted</b>');
    } else {
      try {
        if (!await moderate(chatId, uid, punishment, { snapshot: current })) throw new Error('Permission denied');
        lines.push(punishment === 'kick' ? '❗ Status: <b>kicked from group</b>' : '🚫 Status: <b>banned from group</b>');
      } catch (err) {
        lines.push(`⚠️ ${punishment === 'ban' ? 'Ban' : 'Kick'} failed: ${escapeHtml(String(err.description || err.message).slice(0, 60))}`);
      }
    }
  }
  if (reason) lines.push(`<blockquote>💬 <b>Reason:</b> ${escapeHtml(reason)}</blockquote>`);
  await reply(card('⚠️ <b>WARNING ISSUED</b> ⚠️', lines));
  return true;
}

const warningsBack = id => `antispam_action:${id}:warnings`;
const pending = uid => `phase4:warning-duration:${uid}`;

function formatDuration(seconds) {
  let remaining = seconds;
  const parts = [];
  for (const [unit, length] of [['Month', 2592000], ['Day', 86400], ['Hour', 3600], ['Minute', 60], ['Second', 1]]) {
    const count = Math.floor(remaining / length);
    if (count) parts.push(`${count} ${unit}${count === 1 ? '' : 's'}`);
    remaining %= length;
  }
  return parts.join(' ') || 'Forever';
}

export function parseWarningDuration(raw) {
  const input = raw.trim().toLowerCase();
  const units = [
    [/^(?:mo|mon|months?)$/, 2592000], [/^(?:w|wk|weeks?)$/, 604800], [/^(?:d|days?)$/, 86400],
    [/^(?:h|hrs?|hours?)$/, 3600], [/^(?:m|mins?|minutes?)$/, 60], [/^(?:s|secs?|seconds?)$/, 1],
  ];
  let seconds = 0;
  if (/^\d+$/.test(input)) seconds = Number(input);
  else for (const [, amount, unit] of input.matchAll(/(\d+)\s*([a-z]+)/g)) {
    const multiplier = units.find(([pattern]) => pattern.test(unit))?.[1];
    if (!multiplier) return null;
    seconds += Number(amount) * multiplier;
  }
  return seconds >= 30 && seconds <= 31536000 ? seconds : null;
}

async function settingsValues(cid) {
  const state = await warningSettings(cid);
  const [limit, duration] = await Promise.all([
    getGroupSetting(cid, 'warn_limit', '3'), getGroupSetting(cid, 'warn_duration_seconds', '1800'),
  ]);
  return { ...state, limit: Number(limit), duration: Number(duration) };
}

async function renderWarnings(cid, list = false) {
  const { limit, punishment, duration } = await settingsValues(cid);
  if (list) {
    const warned = await db.all('SELECT user_id,warning_count FROM group_warnings WHERE chat_id=:c AND warning_count>0 ORDER BY warning_count DESC,updated_at DESC LIMIT 12', { ':c': cid });
    const lines = ['📄 <b>Warned Users List</b>', '━━━━━━━━━━━━━━━━━━'];
    const rows = warned.map(({ user_id: uid, warning_count: count }) => {
      lines.push(`• <code>${uid}</code> — <b>${count}/${limit}</b> warnings`);
      return [button(`🧹 Clear ${uid} (${count}/${limit})`, `setlive:warn_clr:${cid}:${uid}`)];
    });
    if (warned.length) rows.push([button('🗑️ Clear ALL Warnings', `setlive:warn_clr_all:${cid}`)]);
    else lines.push('No users currently have active warnings in this group.');
    rows.push([button('🔙 Back', warningsBack(cid))]);
    return { text: lines.join('\n'), reply_markup: markup(rows) };
  }
  const display = punishment === 'mute' ? duration > 0 ? 'Mute ' + formatDuration(duration) : 'Mute (Forever)' : punishment[0].toUpperCase() + punishment.slice(1);
  const opt = (label, key) => button(label + (punishment === key ? ' ✅' : ''), `setlive:warn_pun:${key}:${cid}`);
  const rows = [
    [button('📄 Warned List', `setlive:warn_list:${cid}`)],
    [opt('✖️ Off', 'off'), opt('❗ Kick', 'kick')],
    [opt('🔇 Mute', 'mute'), opt('🚫 Ban', 'ban')],
  ];
  if (punishment === 'mute') rows.push([button('🔇⏱ Set mute duration', `setlive:warn_dur:${cid}`)]);
  rows.push([2, 3, 4, 5, 6].map(n => button(String(n) + (n === limit ? ' ✅' : ''), `setlive:warn_max:${n}:${cid}`)),
    [button('🔙 Back', `settings_antispam:${cid}`), button('🏠 Dashboard', `settings_group:${cid}`)]);
  const text = `❗ <b>User warnings</b>\nThe warning system allows you to give <u>warnings to users</u> for incorrect behavior in the group, before actually punishing them.\n\nFrom this menu you can set:\n• the <u>punishment</u> for users who exceed the maximum of warnings allowed\n• the <u>maximum number of warns allowed</u>\n\n<b>Punishment:</b> ${display}\n<b>Max Warns allowed:</b> ${limit}`;
  return { text, reply_markup: markup(rows) };
}

export async function handleWarningSettings(cq) {
  const [prefix, first, second, third] = String(cq.data).split(':');
  const home = prefix === 'antispam_action' && second === 'warnings';
  if (!home && !(prefix === 'setlive' && ['warn_pun', 'warn_max', 'warn_limit', 'warn_dur', 'warn_dur_rm', 'warn_list', 'warn_clr', 'warn_clr_all'].includes(first))) return false;
  const cid = Number(home ? first : ['warn_pun', 'warn_max'].includes(first) ? third : second);
  if (!cid || !await canManageGroupSettings(cid, cq.from.id)) {
    await answer(cq, NO_ACCESS_ALERT, true);
    return true;
  }
  if (home) await kv.delete(pending(cq.from.id));
  const mutations = ['warn_pun', 'warn_max', 'warn_limit', 'warn_dur', 'warn_dur_rm', 'warn_clr', 'warn_clr_all'];
  if (mutations.includes(first) && !await enforceParentLock(cq, cid, 'antispam:warnings', 'Warnings')) return true;
  let toast;
  if (first === 'warn_pun' && ['off', 'kick', 'mute', 'ban'].includes(second)) {
    await setGroupSetting(cid, 'warn_punishment', second);
    toast = 'Punishment: ' + second[0].toUpperCase() + second.slice(1);
  } else if (first === 'warn_max' && /^[2-6]$/.test(second)) {
    await setGroupSetting(cid, 'warn_limit', second);
    toast = 'Max Warns set to ' + second;
  } else if (first === 'warn_limit') {
    await kv.set(pending(cq.from.id), { cid, kind: 'limit' });
    await answer(cq);
    await edit(cq, "✏️ <b>Warn Limit</b>\n<i>Sets how many warnings a member can get before they're automatically banned.</i>\n\nSend the new value as your next DM message (1–20).\n\n<i>Send /cancel to back out without changing anything.</i>", markup([[button('❌ Cancel', warningsBack(cid))]]));
    return true;
  } else if (first === 'warn_dur') {
    const { punishment, duration } = await settingsValues(cid);
    await kv.set(pending(cq.from.id), { cid, kind: 'duration' });
    await answer(cq);
    await edit(cq, `Send now the duration of the chosen punishment (<b>${punishment === 'ban' ? 'Ban' : 'Mute'}</b>)\n\n<b>Minimum:</b> 30 seconds\n<b>Maximum:</b> 365 days\n\n<b>Example of format:</b> <code>3 month 2 days 12 hours 4 minutes 34 seconds</code>\n\n<b>Current duration:</b> ${formatDuration(duration)}`, markup([
      [button('0️⃣ Remove duration', `setlive:warn_dur_rm:${cid}`)], [button('❌ Cancel', warningsBack(cid))],
    ]));
    return true;
  } else if (first === 'warn_dur_rm') {
    await kv.delete(pending(cq.from.id));
    await setGroupSetting(cid, 'warn_duration_seconds', '0');
    toast = '0️⃣ Duration removed (Forever).';
  } else if (first === 'warn_clr' && Number(third)) {
    await db.run('DELETE FROM group_warnings WHERE chat_id=:c AND user_id=:u', bind(cid, Number(third)));
    toast = `Cleared warnings for ${third}`;
  } else if (first === 'warn_clr_all') {
    const result = await db.run('DELETE FROM group_warnings WHERE chat_id=:c AND warning_count>0', { ':c': cid });
    toast = `Cleared warnings for ${result.rowsAffected} user(s).`;
  }
  await answer(cq, toast);
  const panel = await renderWarnings(cid, ['warn_list', 'warn_clr', 'warn_clr_all'].includes(first));
  await edit(cq, panel.text, panel.reply_markup);
  return true;
}

export async function handleWarningInput(msg) {
  if (msg.chat.type !== 'private' || !msg.from?.id || typeof msg.text !== 'string') return false;
  const key = pending(msg.from.id);
  const prompt = await kv.get(key);
  if (!prompt) return false;
  const { cid, kind } = prompt;
  if (!await canApplySettingsInput(cid, msg.from.id, 'antispam:warnings', 'Warnings')) {
    await kv.delete(key);
    return false;
  }
  if (/^\/?cancel$/i.test(msg.text.trim())) {
    await kv.delete(key);
    await send(msg, 'Cancelled.', { reply: true });
    return true;
  }
  if (kind === 'limit') {
    const raw = msg.text.trim();
    const limit = /^[+]?\d+$/.test(raw) ? Number(raw) : 0;
    if (limit < 1 || limit > 20) await send(msg, '❌ Please enter a valid number between 1 and 20, or send /cancel.', { reply: true });
    else {
      await kv.delete(key);
      await setGroupSetting(cid, 'warn_limit', String(limit));
      const panel = await renderWarnings(cid);
      await send(msg, `✅ <b>Warn Limit updated — now ${limit}.</b>`, { reply: true });
      await send(msg, panel.text, { reply: true, reply_markup: panel.reply_markup });
    }
    return true;
  }
  const seconds = parseWarningDuration(msg.text);
  if (seconds === null) {
    await send(msg, '❌ Invalid duration.\nMinimum: 30 seconds | Maximum: 365 days.\nExample: <code>30 minutes</code> ya <code>2 days 12 hours</code> (or send /cancel).', { reply: true });
  } else {
    await kv.delete(key);
    await setGroupSetting(cid, 'warn_duration_seconds', String(seconds));
    const panel = await renderWarnings(cid);
    await send(msg, `✅ <b>Duration updated — ${formatDuration(seconds)}.</b>\n\n${panel.text}`, { reply_markup: panel.reply_markup, reply: true });
  }
  return true;
}

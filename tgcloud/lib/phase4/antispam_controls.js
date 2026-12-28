import { cache, db, kv } from 'sdk';
import { canManageGroupSettings, escapeHtml, isChatAdmin, isOwner, setGroupSetting } from '../config.js';
import { enforceParentLock, enforceToggleLock, canApplySettingsInput } from '../settings_rbac.js';
import { containsQr } from '../qr_guard.js';
import { isApprovedMember } from '../moderation.js';
import { extractSettingsHtml } from '../settings_customizer.js';
import { cleanFirstName, enforceFlood, floodPrecheck } from './antispam_flood_pro.js';
import { checkLinks, countAllowedLinks } from './link_type_rules.js';
import { member, moderate, permissions, protectedMember } from './moderation_shield.js';
import { actionKeyboard, answer, button, deleteMessage, edit, fullName, groupMessage, markup, mention, send } from './shared.js';
import { saveActiveMute, ownerActionNotice, activeMute } from './ban_words.js';

const flags = { words: 'banned_words_enabled', flood: 'flood_enabled', links: 'links_enabled', qr: 'qr_enabled' };
const labels = { words: 'Profanity Filter', flood: 'Flood Protection', links: 'Link Restrictions', qr: 'QR Code Blocker' };
const punishments = { mute: '🔇 MUTE', ban: '🔨 BAN', kick: '👢 KICK', delete: '🗑️ DELETE' };
const durations = [10, 30, 60, 360, 720, 1440];
const defaults = {
  banned_words_enabled: 0, flood_enabled: 0, links_enabled: 0, qr_enabled: 0,
  flood_limit: 5, qr_punishment: 'mute', flood_punishment: 'mute', link_punishment: 'mute',
  scam_link_punishment: 'mute', bw_punishment: 'mute', bw_mute_minutes: 30, bw_ai_detect: 1,
};
const scamLinks = /(?:free[-_ ]?(?:robux|nitro|spin|gift|money|crypto|airdrop|bonus|claim|reward)|bit\.ly|tinyurl\.com|cutt\.ly|t\.co|rb\.gy|clck\.ru|grabify|iplogger|airdrop|claim[-_ ]?now|wallet[-_ ]?connect|seed[-_ ]?phrase|kyc[-_ ]?update)/i;

export async function antispamSettings(chatId) {
  const cfg = { ...defaults, ...await db.get('SELECT * FROM group_antispam_settings WHERE chat_id=:c', { ':c': chatId }) };
  for (const field of ['qr_punishment', 'flood_punishment', 'link_punishment', 'scam_link_punishment', 'bw_punishment']) {
    cfg[field] = String(cfg[field]).toLowerCase();
    if (!Object.hasOwn(punishments, cfg[field])) cfg[field] = 'mute';
  }
  if (!(cfg.flood_limit >= 2 && cfg.flood_limit <= 100)) cfg.flood_limit = 5;
  if (!(cfg.bw_mute_minutes >= 1 && cfg.bw_mute_minutes <= 43200)) cfg.bw_mute_minutes = 30;
  return cfg;
}

async function setField(chatId, field, value) {
  const cols = [...Object.values(flags)];
  const values = { ':c': chatId, ':v': value };
  if (!cols.includes(field)) cols.push(field);
  await db.run(`INSERT INTO group_antispam_settings (chat_id,${cols.join(',')})
    VALUES (:c,${cols.map(col => col === field ? ':v' : '0').join(',')})
    ON CONFLICT(chat_id) DO UPDATE SET ${field}=:v, updated_at=CURRENT_TIMESTAMP`, values);
  return value;
}

export async function applyGuardPunishment(chatId, userId, punishment, minutes = 30, source = 'flood') {
  try {
    if (punishment === 'mute' && source === 'link' && await activeMute(chatId, userId)) throw new Error('Already muted');
    if (punishment !== 'delete' && !await moderate(chatId, userId, punishment, { seconds: minutes * 60, permissionPatch: source === 'qr' ? { can_send_messages: false } : undefined })) throw new Error('Permission denied');
    if (punishment === 'mute' && source !== 'qr') await saveActiveMute(chatId, userId, minutes * 60);
  } catch (err) {
    const failure = punishment === 'mute' && source === 'flood' ? ': ' + escapeHtml(String(err.description || err.message).slice(0, 80)) : '';
    return { ok: false, line: punishment === 'mute' && source === 'link'
      ? '🗑️ <b>Action:</b> Message removed.'
      : `🗑️ <b>Action:</b> Message removed (${punishment} failed${failure}).` };
  }
  const lines = {
    mute: `🔇 <b>Action:</b> Message deleted &amp; member muted for ${minutes} minutes${minutes === 360 ? ' (6 hours)' : ''}.`,
    kick: '👢 <b>Action:</b> Message deleted &amp; member kicked.',
    ban: '🔨 <b>Action:</b> Message deleted &amp; member banned.',
    delete: '🗑️ <b>Action:</b> Message removed.',
  };
  return { ok: true, line: lines[punishment] };
}

export async function handleAntispamMessage(msg) {
  if (!groupMessage(msg) || !msg.from || msg.from.is_bot || await isOwner(msg.from.id)) return false;
  const cid = msg.chat.id;
  const uid = msg.from.id;
  if (await floodPrecheck(msg)) return true;
  const cfg = await antispamSettings(cid);
  if (!cfg.links_enabled && !cfg.qr_enabled && !cfg.flood_enabled) return false;
  const target = await member(cid, uid);
  if (!target || await isApprovedMember(cid, uid) || ['administrator', 'creator'].includes(target.status)) return false;
  const blocked = cfg.links_enabled && await checkLinks(msg.chat, msg.text || msg.caption || '', [...(msg.entities || []), ...(msg.caption_entities || [])], 'chat', scamLinks);
  const qr = !blocked && cfg.qr_enabled && await containsQr(msg);
  if (blocked || qr) {
    await deleteMessage(msg);
    const punishment = qr ? cfg.qr_punishment : blocked.scam ? cfg.scam_link_punishment : cfg.link_punishment;
    const { line } = await applyGuardPunishment(cid, uid, punishment, qr ? 360 : 30, qr ? 'qr' : 'link');
    const title = qr ? 'QR Code Blocker Triggered' : blocked.scam ? 'Scam Link Blocked' : 'Link Restriction Triggered';
    const reason = qr ? 'Sending images or stickers containing QR codes is not allowed in this group.' : `${blocked.label} is not allowed in this group.`;
    if (qr || await cache.add(`phase4:notice:${cid}:${uid}:${title}`, 1, { ttl: 15 }).catch(() => true)) {
      await send(msg, `🛡️ <b>${title}</b>\n\n👤 <b>Member:</b> ${mention(uid, cleanFirstName(msg.from))} (<code>${uid}</code>)\n${line}\n📌 <b>Reason:</b> ${escapeHtml(reason)}`,
        { reply_markup: actionKeyboard(cid, uid, qr ? 'qract' : 'lnkact') }).catch(() => {});
    }
    return true;
  }
  return cfg.flood_enabled ? enforceFlood(msg, cfg, action => applyGuardPunishment(cid, uid, action)) : false;
}

export async function handleGuardAction(cq) {
  const [prefix, action, rawChat, rawUser] = String(cq.data).split(':');
  const sources = { qract: 'QR Code Blocker', lnkact: 'Link Blocker', fldact: 'Flood Protection' };
  if (!Object.hasOwn(sources, prefix)) return false;
  const cid = Number(rawChat), uid = Number(rawUser);
  if (!cid || !uid || !['unmute', 'ban', 'kick'].includes(action)) await answer(cq, 'Invalid action.', true);
  else if (!await isChatAdmin(cid, cq.from?.id)) await answer(cq, '🔒 Only group admins or the bot owner can use these actions.', true);
  else {
    const target = await member(cid, uid);
    if (await protectedMember(cid, uid, target)) {
      await answer(cq, '🛡️ This user is protected.', true);
      return true;
    }
    const name = target?.user ? fullName(target.user) : 'Member';
    const [result, announcement, toast, dm] = {
      unmute: ['🔊 Member unmuted; messaging permission restored.', '🔊', '🔊 Member unmuted!', '🔓 Unmuted by an admin'],
      ban: ['🔨 Member banned.', '🚫', '🔨 Member banned!', '🚫 Banned by an admin'],
      kick: ['👢 Member kicked from the group.', '👢', '👢 Member kicked!', '👢 Kicked by an admin'],
    }[action];
    try {
      if (!await moderate(cid, uid, action, { snapshot: target, permissionPatch: action === 'unmute' ? permissions(true) : undefined })) throw new Error('Permission denied');
      await answer(cq, toast, true);
      if (cq.message) await edit(cq, `${extractSettingsHtml(cq.message)}\n\n<b>Action Result:</b> ${result}`);
      const thread = cq.message?.message_thread_id;
      await send({ chat: { id: cid } }, `${announcement} ${mention(uid, name)} was ${{ unmute: 'unmuted', ban: 'banned', kick: 'kicked' }[action]} by an admin.`, { thread });
      await ownerActionNotice(cid, cq.message?.chat.title, dm, uid, name, cq.from.id, sources[prefix], thread);
    } catch (err) {
      await answer(cq, `❌ Failed: ${String(err.description || err.message).slice(0, 120)}`, true);
    }
  }
  return true;
}

function formatMinutes(minutes) {
  const h = Math.floor(minutes / 60), m = minutes % 60;
  return h ? `${h}h${m ? ' ' + m + 'm' : ''}` : `${m}m`;
}

const sections = { qr_settings: 'qr', bw_settings: 'words', flood_settings: 'flood', link_settings: 'links' };
export async function renderGuardPanel(chatId, prefix) {
  const kind = sections[prefix];
  const cfg = await antispamSettings(chatId);
  const control = (text, action) => button(text, `${prefix}:${chatId}:${action}`);
  const toggle = control(`${cfg[flags[kind]] ? '🟢' : '⚪'} ${labels[kind].toUpperCase()}`, 'toggle');
  const [icon, title] = { qr: ['⬛', 'QR Code Blocker'], words: ['🚫', 'Banned Words'], flood: ['🌊', 'Flood Protection'], links: ['🔗', 'Link Restrictions'] }[kind];
  let text = `${icon} <b>${title}</b>\n<i>Anti-Spam › ${title}</i>\n━━━━━━━━━━━━━━━━━━━━`;
  const rows = [[toggle]];
  if (kind === 'qr') rows[0].push(control(`⚖️ QR PUNISHMENT: ${punishments[cfg.qr_punishment]}`, 'punish'));
  if (kind === 'words') rows.push(
    [control(`🤖 AI DETECT: ${cfg.bw_ai_detect ? '🟢 ON' : '🔴 OFF'}`, 'ai')],
    [control(`⚖️ FOUL PUNISHMENT: ${punishments[cfg.bw_punishment]}`, 'punish')],
    [control(`⏱️ MUTE DURATION: ${formatMinutes(cfg.bw_mute_minutes)}`, 'dur')],
  );
  if (kind === 'flood') {
    rows[0].push(control(`🔢 FLOOD MESSAGE LIMIT (${cfg.flood_limit})`, 'limit'));
    rows.push([control(`⚖️ FLOOD PUNISHMENT: ${punishments[cfg.flood_punishment]}`, 'punish')]);
    text += '\n\n▸ <b>/setfloodlimit</b> — Sets how many rapid messages trigger flood action.';
  }
  if (kind === 'links') {
    const { allowed, banned } = await countAllowedLinks(chatId, 'chat');
    rows.push([button(`🎛 LINK TYPES (Allow/Ban) · ${allowed} Allowed`, `ltr:open:chat:${chatId}`)],
      [control(`⚖️ LINK PUNISHMENT: ${punishments[cfg.link_punishment]}`, 'punish')],
      [control(`⚖️ SCAM LINK PUNISHMENT: ${punishments[cfg.scam_link_punishment]}`, 'scam')]);
    text += `\nAllowed types: <b>${allowed}</b> · Banned types: <b>${banned}</b>\n<i>Tap Link Types to allow/ban YouTube, Telegram, Facebook, Website &amp; more.</i>`;
  }
  rows.push([button('◀️ BACK', `settings_antispam:${chatId}`), button('🏠 DASHBOARD', `settings_group:${chatId}`)]);
  return { text, reply_markup: markup(rows) };
}

const pendingKey = uid => `phase4:flood-limit:${uid}`;
const targetKey = uid => `phase4:flood-target:${uid}`;

export async function handleGuardSettings(cq, home) {
  const [prefix, rawId, action = 'open'] = String(cq.data).split(':');
  const homeToggle = prefix === 'antispam_action' && Object.hasOwn(flags, action);
  const kind = homeToggle ? action : sections[prefix];
  if (!kind) return false;
  const chatId = Number(rawId);
  if (!await canManageGroupSettings(chatId, cq.from?.id)) {
    await answer(cq, homeToggle ? '🔒 Owner only.' : '🔒 Bot Owner only.', true);
    return true;
  }
  const cfg = await antispamSettings(chatId);
  const parent = `antispam:${kind}`;
  let toast;
  if (action === 'toggle' || homeToggle || (kind === 'words' && action === 'ai')) {
    const ai = action === 'ai';
    const field = ai ? 'bw_ai_detect' : flags[kind];
    const next = !cfg[field];
    const name = ai ? 'AI Profanity Detect' : homeToggle && kind === 'words' ? 'Banned Words' : labels[kind];
    if (!await enforceToggleLock(cq, chatId, ai ? 'antispam:bw_ai' : parent, name, next)) return true;
    await setField(chatId, field, Number(next));
    if (kind === 'qr') await setGroupSetting(chatId, 'block_qr', next ? '1' : '0');
    toast = homeToggle ? `${name} ${next ? 'enabled' : 'disabled'} for this group.` : `${ai ? '🤖 ' : ''}${name} ${next ? 'ON 🟢' : 'OFF 🔴'}`;
  } else if (['punish', 'scam', 'dur', 'limit'].includes(action)) {
    if (!await enforceParentLock(cq, chatId, parent, labels[kind])) return true;
    if (action === 'limit' && kind === 'flood') {
      await kv.set(pendingKey(cq.from.id), chatId);
      await kv.set(targetKey(cq.from.id), chatId);
      await send(cq.message, '🔢 <b>Flood Message Limit</b>\n\nSend how many rapid messages trigger flood action (2–100), or use <code>/setfloodlimit &lt;number&gt;</code>.',
        { reply: true, reply_markup: { force_reply: true, selective: true } });
      return true;
    }
    if (action === 'dur' && kind === 'words') {
      const index = durations.includes(cfg.bw_mute_minutes) ? durations.indexOf(cfg.bw_mute_minutes) : 1;
      const next = durations[(index + 1) % durations.length];
      await setField(chatId, 'bw_mute_minutes', next);
      toast = `Mute Duration: ${formatMinutes(next)}`;
    } else if (action === 'punish' || (kind === 'links' && action === 'scam')) {
      const [key, label] = action === 'scam' ? ['scam_link', 'Scam Link'] :
        { qr: ['qr', 'QR'], flood: ['flood', 'Flood'], words: ['bw', 'Foul'], links: ['link', 'Link'] }[kind];
      const field = key + '_punishment';
      const choices = Object.keys(punishments);
      const next = choices[(choices.indexOf(cfg[field]) + 1) % choices.length];
      await setField(chatId, field, next);
      toast = `${label} Punishment: ${punishments[next]}`;
    }
  }
  if (toast) await answer(cq, toast);
  const panel = homeToggle ? await home(chatId) : await renderGuardPanel(chatId, prefix);
  await edit(cq, panel.text, panel.reply_markup);
  return true;
}

export async function handleFloodInput(msg, command, args = '') {
  const uid = msg.from?.id;
  if (!uid) return false;
  if (command === 'setfloodlimit') {
    if (!await isOwner(uid)) return true;
    const limit = args.trim().split(/\s+/)[0];
    const group = groupMessage(msg) ? msg.chat.id : await kv.get(targetKey(uid));
    let text;
    if (!limit) text = 'Usage: /setfloodlimit <2-100>';
    else if (!/^[+-]?\d+$/.test(limit)) text = '❌ Send a valid number between 2 and 100.';
    else if (!group) text = '❌ Select a group from Flood Protection settings first.';
    else {
      const saved = await setField(group, 'flood_limit', Math.max(2, Math.min(100, Number(limit))));
      await kv.delete(targetKey(uid));
      await send(msg, `✅ Flood message limit set to <b>${saved}</b> messages / 8s.`, { reply: true });
      return true;
    }
    await send(msg, text, { reply: true, html: false });
    return true;
  }
  if (msg.chat.type !== 'private') return false;
  const group = await kv.get(pendingKey(uid));
  if (!group) return false;
  if (!await canApplySettingsInput(group, uid, 'antispam:flood', 'Flood Protection')) {
    await kv.delete(pendingKey(uid));
    return false;
  }
  const raw = String(msg.text || '').trim();
  const cancel = /^\/?cancel$/i.test(raw);
  const valid = /^[+]?\d+$/.test(raw) && Number(raw) >= 2 && Number(raw) <= 100;
  if (cancel || valid) await kv.delete(pendingKey(uid));
  if (valid) await setField(group, 'flood_limit', Number(raw));
  await send(msg, cancel ? 'Cancelled.' : valid ? `✅ Flood Message Limit updated to <b>${Number(raw)}</b>.` : '❌ Send a number between 2 and 100 (or /cancel).', { reply: true });
  return true;
}

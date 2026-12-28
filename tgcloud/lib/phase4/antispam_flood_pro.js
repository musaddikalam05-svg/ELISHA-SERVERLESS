import { api, db } from 'sdk';
import { escapeHtml } from '../config.js';
import { actionKeyboard, deleteMessage, mention, send } from './shared.js';

const crash = /[\u{12000}-\u{1254F}\uFDFD\uFDFA\u06DD\u070F\u202A-\u202E\u2066-\u2069]/gu;
const invis = /[\u200B-\u200F\u202A-\u202E\u2060-\u206F\uFEFF\u034F\u115F\u1160\u3164\uFFA0]/gu;
const combining = /[\p{Mn}\p{Me}]/u;
const bindings = msg => ({ ':c': msg.chat.id, ':u': msg.from.id });
export const floodWindow = 8;

export function cleanFirstName(user, limit = 24) {
  let run = 0;
  let name = [...String(user?.first_name || '').replace(crash, '').replace(invis, '')].filter(char => {
    if (/[\p{Cc}\p{Cs}\p{Co}]/u.test(char)) return false;
    run = combining.test(char) ? run + 1 : 0;
    return run <= 1;
  }).join('').trim().replace(/\s+/g, ' ') || 'Member';
  if ([...name].length > limit) name = [...name].slice(0, Math.max(1, limit - 1)).join('').trimEnd() + '…';
  return name;
}

export function isCrashUnicodeSpam(text) {
  const chars = [...text];
  return [...text.matchAll(crash)].length >= 12 ||
    (chars.length >= 40 && chars.filter(char => combining.test(char)).length >= Math.max(45, chars.length * 0.45));
}

function signature(msg) {
  const text = (msg.text || msg.caption || '').trim();
  if (text) return 't:' + [...text.toLowerCase().replace(/\s+/g, ' ')].slice(0, 120).join('');
  if (msg.sticker) return 's:' + (msg.sticker.file_unique_id || msg.sticker.emoji || '');
  if (msg.animation) return 'g:' + (msg.animation.file_unique_id || '');
  return '';
}

export async function floodPrecheck(msg, now = Date.now() / 1000) {
  const state = await db.get('SELECT locked_until FROM phase4_flood_state WHERE chat_id=:c AND user_id=:u', bindings(msg));
  if (!(state?.locked_until > now)) return false;
  await deleteMessage(msg);
  return true;
}

async function sweep(msg, ids) {
  if (ids.length > 1) {
    try {
      await api.deleteMessages({ chat_id: msg.chat.id, message_ids: ids });
      return ids.length;
    } catch {}
  }
  let count = 0;
  for (let offset = 0; offset < ids.length; offset += 8) {
    const results = await Promise.allSettled(ids.slice(offset, offset + 8).map(message_id => api.deleteMessage({ chat_id: msg.chat.id, message_id })));
    count += results.filter(result => result.status === 'fulfilled').length;
  }
  return count;
}

export async function enforceFlood(msg, cfg, punish, now = Date.now() / 1000) {
  if (await floodPrecheck(msg, now)) return true;
  const key = bindings(msg);
  const sig = signature(msg);
  const album = String(msg.media_group_id || '');
  const limit = cfg.flood_limit;
  const inserted = await db.run(`INSERT OR IGNORE INTO phase4_flood_events VALUES (:c,:u,:m,:n,:s,:a)`, {
    ...key, ':m': msg.message_id, ':n': now, ':s': sig, ':a': album,
  });
  if (inserted.rowsAffected === 0) return false;
  const events = await db.all(`SELECT message_id, received_at, signature, album FROM phase4_flood_events
    WHERE chat_id=:c AND user_id=:u AND received_at>=:start ORDER BY received_at DESC,message_id DESC LIMIT 64`,
  { ...key, ':start': now - floodWindow - 2 });
  if (msg.message_id % 32 === 0) {
    await db.run('DELETE FROM phase4_flood_events WHERE received_at<:start', { ':start': now - floodWindow - 2 });
    await db.run('DELETE FROM phase4_flood_state WHERE locked_until<:now AND alert_until<:now', { ':now': now });
  }
  const albums = new Map();
  const counted = events.toReversed().filter(event => {
    if (event.received_at < now - floodWindow) return false;
    if (!event.album) return true;
    const previous = albums.get(event.album);
    albums.set(event.album, event.received_at);
    return previous === undefined || event.received_at - previous > 5;
  }).slice(-48);
  const rapid = counted.filter(event => event.received_at >= now - 1.8).length;
  const duplicates = counted.filter(event => event.signature === sig).length;
  let reason;
  if (isCrashUnicodeSpam(msg.text || msg.caption || '')) reason = 'Sending lag/crash Unicode spam characters is not allowed.';
  else if (counted.length > limit) reason = `Sending more than ${limit} messages within 8 seconds (flooding) is not allowed.`;
  else if (limit >= 3 && rapid >= Math.min(limit, 4)) reason = `Rapid burst flooding (${rapid} messages in under 2s) is not allowed.`;
  else if (sig && duplicates >= Math.max(3, Math.min(limit, 4))) reason = 'Repeated identical message spamming is not allowed.';
  if (!reason) return false;

  const { rows: [claim] } = await db.run(`INSERT INTO phase4_flood_state VALUES (:c,:u,:lock,0)
    ON CONFLICT(chat_id,user_id) DO UPDATE SET locked_until=excluded.locked_until
    WHERE locked_until<=:now RETURNING alert_until`, { ...key, ':lock': now + 20, ':now': now });
  if (!claim) {
    await deleteMessage(msg);
    return true;
  }
  const shouldAlert = claim.alert_until <= now;
  if (shouldAlert) await db.run('UPDATE phase4_flood_state SET alert_until=:alert WHERE chat_id=:c AND user_id=:u', { ...key, ':alert': now + 45 });
  await db.run('DELETE FROM phase4_flood_events WHERE chat_id=:c AND user_id=:u AND received_at<=:now', { ...key, ':now': now });
  const { ok, line } = await punish(cfg.flood_punishment);
  if (!ok && cfg.flood_punishment === 'mute') {
    await db.run('UPDATE phase4_flood_state SET locked_until=:lock WHERE chat_id=:c AND user_id=:u', { ...key, ':lock': now + 45 });
  }
  const purged = await sweep(msg, [...new Set([msg.message_id, ...events.map(e => e.message_id)])].sort((a, b) => a - b));
  if (shouldAlert) {
    const user = msg.from;
    const text = `🛡️ <b>Flood Protection Triggered</b>\n\n👤 <b>Member:</b> ${mention(user.id, cleanFirstName(user))} (<code>${user.id}</code>)\n${line}${purged > 1 ? `\n🧹 <b>Purged:</b> ${purged} spam messages` : ''}\n📌 <b>Reason:</b> ${escapeHtml(reason)}`;
    await send(msg, text, { reply_markup: actionKeyboard(msg.chat.id, user.id, 'fldact') }).catch(() => {});
  }
  return true;
}

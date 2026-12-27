import { db, kv, tasks } from 'sdk';
import { api } from './tg_api.js';
import { getEnv, isOwner } from './config.js';

export async function recordPrivateStart(user) {
  if (!user || user.is_bot || await isOwner(user.id)) return;
  const now = new Date().toISOString().replace('Z', '+00:00');
  await db.run(`INSERT INTO scholars_dm_recipients(id,username,first_name,last_name,first_started_at,last_started_at)
    VALUES (:id,:username,:first,:last,:at,:at) ON CONFLICT(id) DO UPDATE SET username=excluded.username,first_name=excluded.first_name,last_name=excluded.last_name,last_started_at=excluded.last_started_at`,
  { ':id': user.id, ':username': user.username ?? null, ':first': user.first_name ?? null, ':last': user.last_name ?? null, ':at': now });
}
export function splitStartGraphemes(text) {
  const points = Array.from(String(text || '')), out = [];
  const regional = point => point >= 0x1f1e6 && point <= 0x1f1ff;
  for (let i = 0; i < points.length;) {
    let piece = points[i++];
    if (regional(piece.codePointAt(0)) && i < points.length && regional(points[i].codePointAt(0))) { out.push(piece + points[i++]); continue; }
    while (i < points.length) {
      const next = points[i], point = next.codePointAt(0);
      if (/\p{M}/u.test(next) || ['\ufe0f','\ufe0e','\u20e3'].includes(next) || (point >= 0x1f3fb && point <= 0x1f3ff) || (point >= 0xe0020 && point <= 0xe007f)) piece += points[i++];
      else if (next === '\u200d' && i + 1 < points.length) { piece += next + points[i + 1]; i += 2; }
      else break;
    }
    out.push(piece);
  }
  return out;
}
const roundEven = n => { const floor = Math.floor(n); return n - floor === 0.5 ? floor + floor % 2 : Math.round(n); };
export function buildStartFrames(text, maxEdits = 18, cursor = '▌') {
  const clean = String(text || '').trim();
  if (!clean) return [];
  const units = splitStartGraphemes(clean), ends = [];
  units.forEach((unit, i) => { if (unit.trim()) ends.push(i + 1); });
  const candidates = ends.slice(0, -1), budget = Math.max(2, Math.trunc(maxEdits));
  let chosen = candidates;
  if (candidates.length > budget) {
    const prefix = candidates.slice(0, Math.min(10, Math.max(4, budget - 6)));
    const rest = candidates.slice(prefix.length), slots = Math.max(1, budget - prefix.length), tail = [];
    for (let k = 1; k <= slots && rest.length; k++) {
      const end = rest[Math.min(rest.length - 1, Math.max(0, roundEven((k / slots) ** 1.35 * (rest.length - 1))))];
      if (!tail.length || end > tail.at(-1)) tail.push(end);
    }
    chosen = [...prefix, ...tail];
  }
  return [...new Set(chosen.map(end => Array.from(units.slice(0, end).join('')).slice(0, 4090 - Array.from(cursor).length).join('') + cursor))].filter(frame => frame !== clean);
}
const runKey = userId => `elisha:start_animation:${userId}`;
const editFinal = state => api.editMessageText({ chat_id: state.chatId, message_id: state.messageId, text: state.text, reply_markup: state.markup });
export async function sendStartWelcome(msg, view) {
  const text = String(view.text || '').trim() || '👋 Welcome to ELISHA!';
  const enabled = !['0','false','off','no'].includes(String(await getEnv('ELISHA_START_ANIM', '1')).trim().toLowerCase());
  const max = Math.max(6, Math.min(28, Number(await getEnv('ELISHA_START_ANIM_MAX_EDITS', '18')) || 18));
  const frames = enabled && Array.from(text).length >= 3 ? buildStartFrames(text, max) : [];
  if (!frames.length) return api.sendMessage({ chat_id: msg.chat.id, text, reply_markup: view.reply_markup });
  const sent = await api.sendMessage({ chat_id: msg.chat.id, text: frames[0] });
  const state = { chatId: msg.chat.id, messageId: sent.message_id, userId: msg.from.id, text, markup: view.reply_markup, frames, index: 1 };
  await kv.set(runKey(state.userId), state.messageId, { ttl: 300 });
  // SDK delays are integer seconds; Python start.py:25–27 uses 0.08–0.50 seconds.
  try { await tasks.enqueue('start_animation_tick', state, { delay: 1 }); }
  catch { await editFinal(state); }
  return sent;
}
export async function runStartAnimation(state) {
  if (await kv.get(runKey(state.userId)) !== state.messageId || state.index >= state.frames.length) {
    try { await editFinal(state); }
    catch (error) {
      if (/not modified|message to edit not found/i.test(String(error?.message || error))) return;
      await api.sendMessage({ chat_id: state.chatId, text: state.text, reply_markup: state.markup });
    }
    return;
  }
  try {
    await api.editMessageText({ chat_id: state.chatId, message_id: state.messageId, text: state.frames[state.index] });
    await tasks.enqueue('start_animation_tick', { ...state, index: state.index + 1 }, { delay: 1 });
  } catch (error) {
    const retryAfter = Number(error?.parameters?.retry_after || 0);
    if (retryAfter) await tasks.enqueue('start_animation_tick', { ...state, index: state.frames.length }, { delay: Math.max(1, Math.ceil(Math.min(retryAfter, 3))) });
    else if (!/message to edit not found|forbidden/i.test(String(error?.message || error))) await editFinal(state);
  }
}

const escape = value => String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#x27;');
export function buildYptStartReply(user, result, link) {
  const name = escape([user.first_name,user.last_name].filter(Boolean).join(' ') || 'Student');
  if (result === true) return `🎉 <b>YPT Registration Successful!</b>\n\nWelcome, <b>${name}</b>!\nYour registration has been saved successfully.\n\n📚 Study together, grow together, achieve together!\n\n🔗 <a href="${link}">JOIN OUR YPT STUDY GROUP</a>`;
  if (result === false) return `ℹ️ <b>Already Registered!</b>\n\n${name}, you are already registered in YPT.\nYou do not need to register again. ✅\n\n🔗 <a href="${link}">JOIN OUR YPT STUDY GROUP</a>`;
  return '⚠️ <b>Registration temporarily unavailable</b>\n\nPlease try again in a little while.';
}
export async function notifyYptRegistration(user) {
  const d = new Date(), pad = n => String(n).padStart(2,'0');
  const at = `${pad(d.getUTCDate())}-${pad(d.getUTCMonth()+1)}-${d.getUTCFullYear()} ${pad(d.getUTCHours()%12 || 12)}:${pad(d.getUTCMinutes())}:${pad(d.getUTCSeconds())} ${d.getUTCHours()<12?'AM':'PM'} UTC`;
  const name = escape([user.first_name,user.last_name].filter(Boolean).join(' ') || 'Unknown');
  try {
    await api.sendMessage({ chat_id: 8949872235, parse_mode: 'HTML', text: `🔔 <b>NEW YPT REGISTRATION</b>\n\n👤 Name: <a href="tg://user?id=${user.id}">${name}</a>\n🆔 User ID: <code>${user.id}</code>\n🔗 Username: ${user.username?'@'+escape(user.username):'Not set'}\n🕒 Registered: <code>${at}</code>` });
  } catch (error) { console.error('YPT_OWNER_NOTIFY_ERROR:', String(error?.message || error)); }
}
export async function notifyPrivateStart(user) {
  const name = escape([user.first_name,user.last_name].filter(Boolean).join(' ') || 'Unknown');
  const username = user.username ? `\n🔗 Username: @${escape(user.username)}` : '';
  const text = `🔔 <b>NEW USER STARTED ELISHA</b>\n\n👤 Name: <a href="tg://user?id=${user.id}">${name}</a>\n🆔 User ID: <code>${user.id}</code>${username}`;
  try { await tasks.enqueue('start_owner_notify', { text }); }
  catch { await sendPrivateStartNotification({ text }); }
}
export async function sendPrivateStartNotification({ text }) {
  try { await api.sendMessage({ chat_id: 8949872235, text, parse_mode: 'HTML' }); }
  catch (error) { console.error('START_NOTIFY_OWNER_ERROR:', String(error?.message || error)); }
}

import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq } from 'sdk/db';
import { miniappUsers } from '../schema.js';
import { escapeHtml, nowSec, safeKvDel, safeRun, safeSlice } from './config.js';

const UP = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';
const LO = 'abcdefghijklmnopqrstuvwxyz';
const DIG = '0123456789';

function rangeMap(upStart, loStart, digStart, overrides = {}) {
  const m = {};
  if (upStart != null) for (let i = 0; i < UP.length; i++) m[UP[i]] = String.fromCodePoint(upStart + i);
  if (loStart != null) for (let i = 0; i < LO.length; i++) m[LO[i]] = String.fromCodePoint(loStart + i);
  if (digStart != null) for (let i = 0; i < DIG.length; i++) m[DIG[i]] = String.fromCodePoint(digStart + i);
  return { ...m, ...overrides };
}

function strMap(upStr, loStr) {
  const m = {};
  const uArr = Array.from(upStr || '');
  const lArr = Array.from(loStr || '');
  for (let i = 0; i < UP.length && i < uArr.length; i++) m[UP[i]] = uArr[i];
  for (let i = 0; i < LO.length && i < lArr.length; i++) m[LO[i]] = lArr[i];
  return m;
}

const MAPS = [
  ['Bold Serif', rangeMap(0x1D400, 0x1D41A, 0x1D7CE)],
  ['Italic Serif', rangeMap(0x1D434, 0x1D44E, null, { h: '\u210E' })],
  ['Bold Italic', rangeMap(0x1D468, 0x1D482, 0x1D7CE)],
  ['Script Cursive', rangeMap(0x1D49C, 0x1D4B6, null, { B: '\u212C', E: '\u2130', F: '\u2131', H: '\u210B', I: '\u2110', L: '\u2112', M: '\u2133', R: '\u211B', e: '\u212F', g: '\u210A', o: '\u2134' })],
  ['Bold Script', rangeMap(0x1D4D0, 0x1D4EA, 0x1D7CE)],
  ['Fraktur Gothic', rangeMap(0x1D504, 0x1D51E, null, { C: '\u212D', H: '\u210C', I: '\u2111', R: '\u211C', Z: '\u2128' })],
  ['Bold Fraktur', rangeMap(0x1D56C, 0x1D586, 0x1D7CE)],
  ['Double Struck', rangeMap(0x1D538, 0x1D552, 0x1D7D8, { C: '\u2102', H: '\u210D', N: '\u2115', P: '\u2119', Q: '\u211A', R: '\u211D', Z: '\u2124' })],
  ['Sans Clean', rangeMap(0x1D5A0, 0x1D5BA, 0x1D7E2)],
  ['Sans Bold', rangeMap(0x1D5D4, 0x1D5EE, 0x1D7EC)],
  ['Sans Italic', rangeMap(0x1D608, 0x1D622, 0x1D7E2)],
  ['Sans Bold Italic', rangeMap(0x1D63C, 0x1D656, 0x1D7EC)],
  ['Monospace', rangeMap(0x1D670, 0x1D68A, 0x1D7F6)],
  ['Fullwidth', rangeMap(0xFF21, 0xFF41, 0xFF10)],
  ['Small Caps', strMap('ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡxʏᴢ')],
  ['Circled Bubble', rangeMap(0x24B6, 0x24D0, null, { 0: '⓪', 1: '①', 2: '②', 3: '③', 4: '④', 5: '⑤', 6: '⑥', 7: '⑦', 8: '⑧', 9: '⑨' })],
  ['Dark Bubble', rangeMap(0x1F150, 0x1F150, null)],
  ['Squared Box', rangeMap(0x1F130, 0x1F130, null)],
  ['Dark Squared', rangeMap(0x1F170, 0x1F170, null)],
  ['Parenthesized', rangeMap(0x1F110, 0x249C, null)],
];

export const FONT_FRAMES = [
  { id: 'none', label: 'None', pre: '', post: '' },
  { id: 'royal', label: '𓆩 𓆪 Royal', pre: '𓆩 ', post: ' 𓆪' },
  { id: 'spark', label: '✦ Spark', pre: '✦ ', post: ' ✦' },
  { id: 'crown', label: '👑 Crown', pre: '👑 ', post: ' 👑' },
  { id: 'wing', label: '꧁ ꧂ Wings', pre: '꧁ ', post: ' ꧂' },
  { id: 'star', label: '★ Star', pre: '★彡 ', post: ' 彡★' },
  { id: 'bracket', label: '『 』 Box', pre: '『 ', post: ' 』' },
  { id: 'fire', label: '🔥 Fire', pre: '🔥 ', post: ' 🔥' },
];

const EXTRA_DECOR = [
  { name: 'Spaced', fn: (s) => Array.from(s).join(' ') },
  { name: 'Dot Spaced', fn: (s) => Array.from(s).join('·') },
  { name: 'Underline', fn: (s) => Array.from(s).map((c) => (c === ' ' ? ' ' : c + '\u0332')).join('') },
  { name: 'Strike', fn: (s) => Array.from(s).map((c) => (c === ' ' ? ' ' : c + '\u0336')).join('') },
  { name: 'Slash', fn: (s) => Array.from(s).map((c) => (c === ' ' ? ' ' : c + '\u0337')).join('') },
];

function applyMap(text, m) {
  let out = '';
  for (const ch of Array.from(text)) out += m[ch] || ch;
  return out;
}

export function generateAllFonts(rawText, frameId = 'none') {
  const clean = String(rawText || 'ELISHA').trim().slice(0, 48) || 'ELISHA';
  const fr = FONT_FRAMES.find((f) => f.id === frameId) || FONT_FRAMES[0];
  const items = [];
  let idx = 1;
  for (const [name, m] of MAPS) {
    items.push({ id: idx++, name, styled: `${fr.pre}${applyMap(clean, m)}${fr.post}` });
  }
  for (const dec of EXTRA_DECOR) {
    items.push({ id: idx++, name: dec.name, styled: `${fr.pre}${dec.fn(clean)}${fr.post}` });
  }
  for (let i = 0; i < 15; i++) {
    const [baseName, m] = MAPS[i % MAPS.length];
    const f2 = FONT_FRAMES[(i % (FONT_FRAMES.length - 1)) + 1];
    items.push({ id: idx++, name: `${baseName} + ${f2.label}`, styled: `${f2.pre}${applyMap(clean, m)}${f2.post}` });
  }
  return { text: clean, frame: fr, items };
}

const STATE_KEY = (uid) => `elisha:font:${uid}`;

export async function renderFontStudioView(uid, rawText = '', page = 1, frameId = 'none') {
  let st = (await kv.get(STATE_KEY(uid)).catch(() => null)) || { text: 'ELISHA', page: 1, frame: 'none' };
  if (rawText) st.text = String(rawText).trim().slice(0, 48);
  if (page) st.page = page;
  if (frameId) st.frame = frameId;
  await kv.set(STATE_KEY(uid), st, { ttl: 21600 }).catch(() => {});

  const res = generateAllFonts(st.text, st.frame);
  const perPage = 10;
  const totalPages = Math.max(1, Math.ceil(res.items.length / perPage));
  const pg = Math.max(1, Math.min(totalPages, Number(st.page || 1)));
  const slice = res.items.slice((pg - 1) * perPage, pg * perPage);

  const lines = [
    '✨ <b>ELISHA FONT &amp; SYMBOL STUDIO</b>',
    `📝 <b>Text:</b> <code>${escapeHtml(res.text)}</code>  ·  🎭 <b>Frame:</b> <b>${escapeHtml(res.frame.label)}</b>`,
    `📄 <b>Page ${pg}/${totalPages}</b> · <i>Tap any line to copy!</i>`,
    '━━━━━━━━━━━━━━━━━━',
  ];
  for (const it of slice) {
    lines.push(`<b>${String(it.id).padStart(2, '0')}.</b> <code>${escapeHtml(it.styled)}</code>`);
  }

  const nav = [];
  if (pg > 1) nav.push({ text: '◀ Prev', callback_data: `fnt:pg:${pg - 1}:${st.frame}` });
  nav.push({ text: `📄 ${pg}/${totalPages}`, callback_data: 'fnt:noop' });
  if (pg < totalPages) nav.push({ text: 'Next ▶', callback_data: `fnt:pg:${pg + 1}:${st.frame}` });

  const frameRow1 = FONT_FRAMES.slice(0, 4).map((f) => ({
    text: f.id === st.frame ? `• ${f.label}` : f.label,
    callback_data: `fnt:pg:${pg}:${f.id}`,
  }));
  const frameRow2 = FONT_FRAMES.slice(4, 8).map((f) => ({
    text: f.id === st.frame ? `• ${f.label}` : f.label,
    callback_data: `fnt:pg:${pg}:${f.id}`,
  }));

  const applyRow1 = slice.slice(0, 5).map((it) => ({ text: `✨ #${it.id}`, callback_data: `fnt:apply:${it.id}` }));
  const applyRow2 = slice.slice(5, 10).map((it) => ({ text: `✨ #${it.id}`, callback_data: `fnt:apply:${it.id}` }));

  return {
    text: lines.join('\n') + '\n\n<i>Tap ✨ #number below to apply directly to your ELISHA Mini App Profile name!</i>',
    reply_markup: {
      inline_keyboard: [
        applyRow1,
        ...(applyRow2.length ? [applyRow2] : []),
        nav,
        frameRow1,
        frameRow2,
        [
          { text: '✏️ Change Text', callback_data: 'fnt:asktxt' },
          { text: '❌ Close', callback_data: 'fnt:close' },
        ],
      ],
    },
  };
}

const FONT_WIZ_KEY = (uid) => `elisha:font_wiz:${uid}`;

export async function clearFontTextWizard(uid) {
  await safeKvDel(FONT_WIZ_KEY(uid));
}

export async function tryConsumeFontTextWizard(msg) {
  if (!msg || !msg.from?.id) return false;
  const uid = msg.from.id;
  const wiz = await kv.get(FONT_WIZ_KEY(uid)).catch(() => null);
  if (!wiz) return false;
  const raw = (msg.text || '').trim();
  if (!raw || raw.startsWith('/')) return false;
  await clearFontTextWizard(uid);
  const v = await renderFontStudioView(uid, raw, 1, wiz.frame || 'none');
  await api.sendMessage({
    chat_id: msg.chat.id,
    text: v.text,
    parse_mode: 'HTML',
    reply_markup: v.reply_markup,
    ...(msg.message_thread_id ? { message_thread_id: msg.message_thread_id } : {}),
  }).catch(() => {});
  return true;
}

export async function handleFontCallback(cq) {
  const data = String(cq.data || '');
  if (!data.startsWith('fnt:') && !data.startsWith('fnt51:')) return false;
  const parts = data.split(':');
  const act = parts[1];
  const uid = cq.from.id;
  if (act === 'noop') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    return true;
  }
  if (act === 'close') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await api.deleteMessage({ chat_id: cq.message.chat.id, message_id: cq.message.message_id }).catch(() => {});
    return true;
  }
  if (act === 'asktxt') {
    const st = (await kv.get(STATE_KEY(uid)).catch(() => null)) || { frame: 'none' };
    await kv.set(FONT_WIZ_KEY(uid), { frame: st.frame || 'none', ts: nowSec() }, { ttl: 300 }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await api.sendMessage({
      chat_id: cq.message.chat.id,
      text: '✏️ <b>Send your custom text or name</b> (max 48 chars) to generate stylish fonts:',
      parse_mode: 'HTML',
    }).catch(() => {});
    return true;
  }
  if (act === 'apply') {
    const styleId = Number(parts[2] || parts[3] || 1);
    const st = (await kv.get(STATE_KEY(uid)).catch(() => null)) || { text: cq.from.first_name || 'ELISHA', frame: 'none' };
    const res = generateAllFonts(st.text, st.frame);
    const hit = res.items.find((x) => x.id === styleId) || res.items[0];
    const styled = safeSlice(hit?.styled || st.text, 50);
    await safeRun(
      db.insert(miniappUsers)
        .values({
          userId: uid,
          username: cq.from.username || '',
          firstName: cq.from.first_name || 'Scholar',
          lastName: cq.from.last_name || '',
          customDisplayName: styled,
          updatedAt: nowSec(),
        })
        .onConflictDoUpdate({
          target: miniappUsers.userId,
          set: { customDisplayName: styled, updatedAt: nowSec() },
        })
    );
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `✅ Applied "${styled}" to your ELISHA Mini App Profile!`, show_alert: true }).catch(() => {});
    return true;
  }
  if (act === 'pg') {
    const pg = Number(parts[2] || 1);
    const fr = parts[3] || 'none';
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const v = await renderFontStudioView(uid, '', pg, fr);
    await api.editMessageText({
      chat_id: cq.message.chat.id,
      message_id: cq.message.message_id,
      text: v.text,
      parse_mode: 'HTML',
      reply_markup: v.reply_markup,
    }).catch(() => {});
  }
  return true;
}

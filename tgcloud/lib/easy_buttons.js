import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq, and } from 'sdk/db';
import { groupUiOverrides } from '../schema.js';
import { escapeHtml, nowSec, safeKvDel, safeRun, safeSlice } from './config.js';

export const UI_SLOTS = [
  { key: 'private_start_ui', label: '✨ Private /start Welcome UI' },
  { key: 'total_silence_on', label: '🤐 Total Silence ON Notice' },
  { key: 'total_silence_off', label: '🔓 Total Silence OFF Notice' },
  { key: 'sticker_pass_on', label: '🎟 Sticker Pass Active Notice' },
  { key: 'welcome_card', label: '👋 Group Welcome Card' },
  { key: 'night_mode_on', label: '🌙 Night Mode ON Notice' },
  { key: 'day_mode_on', label: '☀️ Day Mode ON Notice' },
];

const WIZ_TTL_SEC = 300;
const WIZ_KEY = (uid) => `ebtn_wiz:${uid}`;

export async function clearEasyBtnWizard(userId) {
  await safeKvDel(WIZ_KEY(userId));
}

export async function getEasyBtnWizard(userId) {
  const w = await kv.get(WIZ_KEY(userId)).catch(() => null);
  if (!w) return null;
  if (nowSec() - Number(w.ts || 0) > WIZ_TTL_SEC) {
    await clearEasyBtnWizard(userId);
    return null;
  }
  return w;
}

export async function setEasyBtnWizard(userId, obj) {
  await kv.set(WIZ_KEY(userId), { ...obj, ts: nowSec() }, { ttl: WIZ_TTL_SEC }).catch(() => {});
}

// Strict parser: NEVER turns plain sentences with spaces or em-dashes into broken https:// URLs!
export function parseButtonLines(rawText) {
  const rows = [];
  let saved = 0;
  let skipped = 0;
  for (const rawLine of String(rawText || '').split('\n')) {
    const line = rawLine.trim();
    if (!line) continue;
    const rowBtns = [];
    for (const part of line.split('&&')) {
      const p = part.trim();
      const idx = p.indexOf(' - ');
      if (idx <= 0) {
        skipped += 1;
        continue;
      }
      const label = safeSlice(p.slice(0, idx).trim(), 60);
      let rhs = p.slice(idx + 3).trim();
      const pipe = rhs.indexOf('|');
      if (pipe > 0) rhs = rhs.slice(0, pipe).trim();
      if (!label || !rhs) {
        skipped += 1;
        continue;
      }
      if (/^(?:popup|alert|copy):/i.test(rhs)) {
        const colon = rhs.indexOf(':');
        const kind = rhs.slice(0, colon).toLowerCase();
        const val = safeSlice(rhs.slice(colon + 1).trim(), 190);
        rowBtns.push({ text: label, kind, val });
        saved += 1;
      } else {
        if (/\s/.test(rhs)) {
          skipped += 1;
          continue;
        }
        let url = rhs;
        if (!/^https?:\/\//i.test(url)) {
          if (/^(?:t\.me\/|telegram\.me\/|[a-z0-9.-]+\.[a-z]{2,})/i.test(url)) {
            url = `https://${url}`;
          } else {
            skipped += 1;
            continue;
          }
        }
        rowBtns.push({ text: label, kind: 'url', url });
        saved += 1;
      }
    }
    if (rowBtns.length) rows.push(rowBtns);
  }
  return { rows, saved, skipped };
}

export function buildMarkupFromButtons(buttonsArr, slotKey, chatId) {
  if (!Array.isArray(buttonsArr) || !buttonsArr.length) return undefined;
  const kb = [];
  for (let r = 0; r < buttonsArr.length; r += 1) {
    const row = [];
    for (let c = 0; c < buttonsArr[r].length; c += 1) {
      const b = buttonsArr[r][c];
      if (b.kind === 'url' && b.url) {
        row.push({ text: b.text, url: b.url });
      } else {
        row.push({ text: b.text, callback_data: `ebpop:${chatId}:${slotKey}:${r}:${c}` });
      }
    }
    if (row.length) kb.push(row);
  }
  return kb.length ? { inline_keyboard: kb } : undefined;
}

export async function getSlotOverride(chatId, slotKey) {
  const row = await db
    .select()
    .from(groupUiOverrides)
    .where(and(eq(groupUiOverrides.chatId, chatId), eq(groupUiOverrides.slotKey, slotKey)))
    .get().catch(() => null);
  if (row) return row;
  return await db
    .select()
    .from(groupUiOverrides)
    .where(and(eq(groupUiOverrides.chatId, 0), eq(groupUiOverrides.slotKey, slotKey)))
    .get().catch(() => null);
}

export async function renderEasyButtonsHub(chatId = 0) {
  const kb = UI_SLOTS.map((s) => [{ text: s.label, callback_data: `ebtn:open:${s.key}:${chatId}` }]);
  kb.push([{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }]);
  return {
    text:
      `🔘 <b>ELISHA EASY BUTTONS & UI STUDIO</b>\n` +
      `Scope: <code>${chatId === 0 ? 'Global' : `Group ${chatId}`}</code>\n` +
      `━━━━━━━━━━━━━━━━━━\n` +
      `Kisi bhi card par tap karke uska <b>Message Text</b> ya <b>Inline Buttons</b> edit karo:`,
    reply_markup: { inline_keyboard: kb },
  };
}

export async function renderSlotEditor(slotKey, chatId = 0) {
  const meta = UI_SLOTS.find((s) => s.key === slotKey) || { key: slotKey, label: slotKey };
  const row = await db
    .select()
    .from(groupUiOverrides)
    .where(and(eq(groupUiOverrides.chatId, chatId), eq(groupUiOverrides.slotKey, slotKey)))
    .get().catch(() => null);
  let btns = [];
  try {
    btns = JSON.parse(row?.buttonsJson || '[]');
  } catch {
    btns = [];
  }
  const btnCount = btns.reduce((acc, r) => acc + (Array.isArray(r) ? r.length : 0), 0);
  const text =
    `<b>${escapeHtml(meta.label)}</b>\n` +
    `Scope: <code>${chatId === 0 ? 'Global' : `Group ${chatId}`}</code> · Status: ${row ? '✨ Custom Saved' : 'Default'}\n` +
    `━━━━━━━━━━━━━━━━━━\n` +
    `📄 <b>Text:</b>\n${row?.customText ? row.customText.slice(0, 600) : '<i>(Default ELISHA text)</i>'}\n\n` +
    `🔘 <b>Buttons Saved:</b> <code>${btnCount}</code>`;

  return {
    text,
    reply_markup: {
      inline_keyboard: [
        [
          { text: '📝 Edit Text', callback_data: `ebtn:edtxt:${slotKey}:${chatId}` },
          { text: '🔘 Edit Buttons', callback_data: `ebtn:edbtn:${slotKey}:${chatId}` },
        ],
        [
          { text: '🚫 Remove Buttons', callback_data: `ebtn:clear:${slotKey}:${chatId}` },
          { text: '↺ Reset Default', callback_data: `ebtn:reset:${slotKey}:${chatId}` },
        ],
        [{ text: '⬅️ Back to Slots', callback_data: `ebtn:hub:${chatId}` }],
      ],
    },
  };
}

export async function handleEasyButtonsCallback(cq) {
  const data = String(cq.data || '');
  if (data.startsWith('ebpop:')) {
    const [, cidStr, slotKey, rStr, cStr] = data.split(':');
    const row = await getSlotOverride(Number(cidStr || 0), slotKey);
    let btns = [];
    try {
      btns = JSON.parse(row?.buttonsJson || '[]');
    } catch {
      btns = [];
    }
    const b = btns[Number(rStr)]?.[Number(cStr)];
    await api.answerCallbackQuery({
      callback_query_id: cq.id,
      text: b?.val || 'Info',
      show_alert: b?.kind === 'alert',
    }).catch(() => {});
    return true;
  }

  if (!data.startsWith('ebtn:')) return false;
  const uid = cq.from?.id || 0;
  const parts = data.split(':');
  const act = parts[1];

  if (act === 'hub') {
    await clearEasyBtnWizard(uid);
    const v = await renderEasyButtonsHub(Number(parts[2] || 0));
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await api.editMessageText({ chat_id: cq.message.chat.id, message_id: cq.message.message_id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }
  if (act === 'open') {
    await clearEasyBtnWizard(uid);
    const v = await renderSlotEditor(parts[2], Number(parts[3] || 0));
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await api.editMessageText({ chat_id: cq.message.chat.id, message_id: cq.message.message_id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }
  if (act === 'edtxt' || act === 'edbtn') {
    const slotKey = parts[2];
    const cid = Number(parts[3] || 0);
    await setEasyBtnWizard(uid, { mode: act, slotKey, chatId: cid });
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const hint =
      act === 'edtxt'
        ? '📝 <b>Send the new HTML Message Text</b> (auto-expires in 5 min, or tap Cancel):'
        : '🔘 <b>Send Button Lines</b>:\n• <code>Title - t.me/YourLink</code>\n• <code>Btn 1 - t.me/a && Btn 2 - t.me/b</code>\n• <code>Info - alert: Your popup text</code>';
    await api.editMessageText({
      chat_id: cq.message.chat.id,
      message_id: cq.message.message_id,
      text: hint,
      parse_mode: 'HTML',
      reply_markup: { inline_keyboard: [[{ text: '❌ Cancel', callback_data: `ebtn:open:${slotKey}:${cid}` }]] },
    }).catch(() => {});
    return true;
  }
  if (act === 'clear') {
    const slotKey = parts[2];
    const cid = Number(parts[3] || 0);
    await safeRun(db.update(groupUiOverrides).set({ buttonsJson: '[]', updatedAt: nowSec() }).where(and(eq(groupUiOverrides.chatId, cid), eq(groupUiOverrides.slotKey, slotKey))));
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Buttons removed ✅' }).catch(() => {});
    const v = await renderSlotEditor(slotKey, cid);
    await api.editMessageText({ chat_id: cq.message.chat.id, message_id: cq.message.message_id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }
  if (act === 'reset') {
    const slotKey = parts[2];
    const cid = Number(parts[3] || 0);
    await safeRun(db.delete(groupUiOverrides).where(and(eq(groupUiOverrides.chatId, cid), eq(groupUiOverrides.slotKey, slotKey))));
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Reset to default ✅' }).catch(() => {});
    const v = await renderSlotEditor(slotKey, cid);
    await api.editMessageText({ chat_id: cq.message.chat.id, message_id: cq.message.message_id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }
  return false;
}

export async function tryConsumeEasyBtnInput(msg) {
  if (msg.chat?.type !== 'private') return false;
  const uid = msg.from?.id || 0;
  const text = (msg.text || '').trim();
  if (!uid || !text || text.startsWith('/')) return false;

  const wiz = await getEasyBtnWizard(uid);
  if (!wiz) return false;
  await clearEasyBtnWizard(uid);

  const existing = await db
    .select()
    .from(groupUiOverrides)
    .where(and(eq(groupUiOverrides.chatId, wiz.chatId), eq(groupUiOverrides.slotKey, wiz.slotKey)))
    .get().catch(() => null);

  if (wiz.mode === 'edtxt') {
    await db
      .insert(groupUiOverrides)
      .values({
        chatId: wiz.chatId,
        slotKey: wiz.slotKey,
        customText: text,
        buttonsJson: existing?.buttonsJson || '[]',
        showPreviewBtn: false,
        updatedAt: nowSec(),
      })
      .onConflictDoUpdate({
        target: [groupUiOverrides.chatId, groupUiOverrides.slotKey],
        set: { customText: text, updatedAt: nowSec() },
      });
    const v = await renderSlotEditor(wiz.slotKey, wiz.chatId);
    await api.sendMessage({ chat_id: msg.chat.id, text: `✅ Custom text saved!\n\n${v.text}`, parse_mode: 'HTML', reply_markup: v.reply_markup });
    return true;
  }

  const parsed = parseButtonLines(text);
  if (parsed.saved === 0) {
    await api.sendMessage({
      chat_id: msg.chat.id,
      text: `⚠️ Koi valid button nahi mila (skipped ${parsed.skipped}). Use <code>Title - t.me/Link</code> format.`,
      parse_mode: 'HTML',
    });
    return true;
  }

  await db
    .insert(groupUiOverrides)
    .values({
      chatId: wiz.chatId,
      slotKey: wiz.slotKey,
      customText: existing?.customText || '',
      buttonsJson: JSON.stringify(parsed.rows),
      showPreviewBtn: false,
      updatedAt: nowSec(),
    })
    .onConflictDoUpdate({
      target: [groupUiOverrides.chatId, groupUiOverrides.slotKey],
      set: { buttonsJson: JSON.stringify(parsed.rows), updatedAt: nowSec() },
    });
  const v = await renderSlotEditor(wiz.slotKey, wiz.chatId);
  await api.sendMessage({
    chat_id: msg.chat.id,
    text: `✅ Saved <code>${parsed.saved}</code> button(s) (skipped ${parsed.skipped}).\n\n${v.text}`,
    parse_mode: 'HTML',
    reply_markup: v.reply_markup,
  });
  return true;
}

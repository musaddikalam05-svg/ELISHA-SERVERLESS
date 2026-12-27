import { kv } from 'sdk';
import { api } from './tg_api.js';
import { isChatAdmin, isOwner, nowSec, safeKvDel, safeSlice, escapeHtml } from './config.js';

const HELP_CATS = [
  ['quiz', '📚 Quiz & Polls', '/quiz, /alldayquiz, /libraryquiz, /quizcard, /todayquiz'],
  ['mod', '🛡️ Moderation', '/ban, /mute, /chup, /warn, /approve, /settings, /antispam'],
  ['ai', '🤖 AI & Doubt Solver', '/ask, /ownerai, /voice, /tagmention, natural Hinglish'],
  ['studio', '🎨 Studios & UI', '/menu, /buttons, /UI, /font, /stickerstudio, /premiumui'],
  ['growth', '📣 Broadcasts & DM', '/promo, /blast, /scholars, /dminbox, /videostory, /dmreport'],
  ['prep', '🎓 NEET/JEE & Mini App', '/app, /tracker, /yakeen, /rts, /ypt, /books'],
];

const UI_OVERRIDE_KEY = (chatId, slot) => `elisha:ui_ov:${chatId}:${slot}`;
const UI_WIZ_KEY = (uid) => `elisha:ui_wiz:${uid}`;

export async function clearUiCloneP4Wizards(uid) {
  await safeKvDel(UI_WIZ_KEY(uid));
}

export function renderExactHelpHub(catKey = 'home') {
  if (catKey === 'home') {
    const kb = [];
    for (let i = 0; i < HELP_CATS.length; i += 2) {
      kb.push(
        HELP_CATS.slice(i, i + 2).map(([k, lbl]) => ({
          text: lbl,
          callback_data: `help:cat:${k}`,
        }))
      );
    }
    kb.push([
      { text: '🎓 Open Mini App', callback_data: 'mpro:home' },
      { text: '❌ Close', callback_data: 'help:close' },
    ]);
    return {
      text:
        '📘 <b>ELISHA A-TO-Z HELP CENTER</b>\n' +
        '━━━━━━━━━━━━━━━━━━\n' +
        'Select a category below to inspect commands, studios &amp; shortcuts:',
      reply_markup: { inline_keyboard: kb },
    };
  }
  const hit = HELP_CATS.find((c) => c[0] === catKey) || HELP_CATS[0];
  return {
    text: `${hit[1]} <b>COMMAND GUIDE</b>\n━━━━━━━━━━━━━━━━━━\n<code>${escapeHtml(hit[2])}</code>`,
    reply_markup: {
      inline_keyboard: [
        [{ text: '◀️ All Categories', callback_data: 'help:home' }],
        [{ text: '🏠 Main Menu', callback_data: 'mpro:home' }],
      ],
    },
  };
}

export async function renderGroupUiCustomizer(chatId, title = 'Group') {
  const slots = ['welcome_text', 'leave_text', 'private_start_ui'];
  const lines = [];
  for (const s of slots) {
    const cur = await kv.get(UI_OVERRIDE_KEY(chatId, s)).catch(() => null);
    lines.push(`• <code>${s}</code>: ${cur ? '🟢 Custom' : '⚪ Default'}`);
  }
  return {
    text:
      `🎨 <b>GROUP UI CUSTOMIZER — ${escapeHtml(safeSlice(title, 30))}</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      lines.join('\n'),
    reply_markup: {
      inline_keyboard: [
        [
          { text: '✏️ Edit Welcome', callback_data: `egui:${chatId}:edit:welcome_text` },
          { text: '✏️ Edit Leave', callback_data: `egui:${chatId}:edit:leave_text` },
        ],
        [
          { text: '↺ Reset Overrides', callback_data: `egui:${chatId}:reset` },
          { text: '⚙️ Settings', callback_data: `settings_group:${chatId}` },
        ],
      ],
    },
  };
}

export async function tryConsumeUiCloneP4Wizard(msg) {
  if (!msg || !msg.from?.id || msg.chat?.type !== 'private' || !await isOwner(msg.from.id)) return false;
  const uid = msg.from.id;
  const wiz = await kv.get(UI_WIZ_KEY(uid)).catch(() => null);
  if (!wiz || !wiz.chatId || !wiz.slot) return false;
  const raw = (msg.text || '').trim();
  if (!raw || raw.startsWith('/')) return false;
  await clearUiCloneP4Wizards(uid);
  await kv.set(UI_OVERRIDE_KEY(wiz.chatId, wiz.slot), safeSlice(raw, 1200)).catch(() => {});
  await api.sendMessage({
    chat_id: msg.chat.id,
    text: `✅ Saved custom <code>${escapeHtml(wiz.slot)}</code> for group <code>${wiz.chatId}</code>!`,
    parse_mode: 'HTML',
  }).catch(() => {});
  return true;
}

export async function handleUiCloneP4Callback(cq) {
  const data = String(cq.data || '');
  const uid = cq.from?.id || 0;
  const edit = async (v) => {
    await api.editMessageText({
      chat_id: cq.message.chat.id,
      message_id: cq.message.message_id,
      text: v.text,
      parse_mode: 'HTML',
      ...(v.reply_markup ? { reply_markup: v.reply_markup } : {}),
    }).catch(() => {});
  };

  if (data.startsWith('help:')) {
    const parts = data.split(':');
    if (parts[1] === 'close') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.deleteMessage({ chat_id: cq.message.chat.id, message_id: cq.message.message_id }).catch(() => {});
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(renderExactHelpHub(parts[1] === 'cat' ? parts[2] : 'home'));
    return true;
  }

  if (data.startsWith('egui:')) {
    const [, cidStr, act, slot] = data.split(':');
    const cid = Number(cidStr || 0);
    if (!await isOwner(uid) || cq.message?.chat?.type !== 'private') {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner-only control', show_alert: true }).catch(() => {});
      return true;
    }
    if (act === 'edit' && slot) {
      await kv.set(UI_WIZ_KEY(uid), { chatId: cid, slot, ts: nowSec() }, { ttl: 300 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({ chat_id: cq.message.chat.id, text: `✏️ Send new text for <code>${escapeHtml(slot)}</code> (/cancel to abort):`, parse_mode: 'HTML' }).catch(() => {});
      return true;
    }
    if (act === 'reset') {
      for (const s of ['welcome_text', 'leave_text', 'private_start_ui']) {
        await safeKvDel(UI_OVERRIDE_KEY(cid, s));
      }
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Reset overrides ✅' }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderGroupUiCustomizer(cid, cq.message?.chat?.title || 'Group'));
    return true;
  }

  return false;
}

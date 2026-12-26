import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq, and } from 'sdk/db';
import { groups, bannedStickers } from '../schema.js';
import {
  escapeHtml,
  getEnv,
  getGroupSetting,
  isChatAdmin,
  isOwner,
  nowSec,
  parseBoolSetting,
  safeRun,
  safeSlice,
  setGroupSetting,
} from './config.js';
import { isGroupCreator } from './phase8_studios.js';

const STSIL_KEY = (chatId) => `elisha:stsil_v91:${chatId}`;
const STDEL_KEY = (chatId, threadId) => `elisha:stdel_topic:${chatId}:${threadId || 0}`;

// ==============================================================================
// 1. STICKER SILENCE v91 (File #118: sticker_silence.py)
//    Modes: 'off' | 'members_only' | 'all' | 'admins_only'
//    Always exempts: Bot Owner, Group Creator, Approved Members, sender_chat!
// ==============================================================================
export async function getStickerSilenceMode(chatId) {
  const rec = await kv.get(STSIL_KEY(chatId)).catch(() => null);
  return rec && typeof rec === 'object' ? String(rec.mode || 'off') : 'off';
}

export async function renderStickerSilencePanel(chatId, title = 'Group') {
  const mode = await getStickerSilenceMode(chatId);
  const badge = {
    off: '⚪ OFF (Stickers Allowed)',
    members_only: '🛡️ Members Only (Admins Exempt)',
    all: '🔇 Everyone (Members + Admins)',
    admins_only: '👑 Admins Only (Members Allowed)',
  }[mode] || '⚪ OFF';

  return {
    text:
      `🔇 <b>STICKER SILENCE v91 — ${escapeHtml(safeSlice(title, 34))}</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Active Mode:</b> <code>${badge}</code>\n` +
      '• <b>Scope:</b> All Forum Topics + General\n' +
      '• <b>Always Exempt:</b> Bot Owner · Group Creator · Approved Members\n\n' +
      '<i>Deletes ONLY stickers (never text, emojis, or photos):</i>',
    reply_markup: {
      inline_keyboard: [
        [
          { text: `${mode === 'members_only' ? '✅ ' : ''}🛡️ Members Only`, callback_data: `stsil:${chatId}:members_only` },
          { text: `${mode === 'all' ? '✅ ' : ''}🔇 All (Mem+Adm)`, callback_data: `stsil:${chatId}:all` },
        ],
        [
          { text: `${mode === 'admins_only' ? '✅ ' : ''}👑 Admins Only`, callback_data: `stsil:${chatId}:admins_only` },
          { text: `${mode === 'off' ? '✅ ' : ''}⚪ Turn OFF`, callback_data: `stsil:${chatId}:off` },
        ],
      ],
    },
  };
}

// ==============================================================================
// 2. TOPIC-SCOPED STICKER DELETE MODE (File #115: sticker_delete_mode.py)
// ==============================================================================
export async function getTopicStickerDeleteCfg(chatId, threadId = 0) {
  const rec = await kv.get(STDEL_KEY(chatId, threadId)).catch(() => null);
  return rec && typeof rec === 'object'
    ? {
        enabled: Boolean(rec.enabled),
        adminsExempt: rec.adminsExempt !== false,
        emojiEnabled: Boolean(rec.emojiEnabled),
      }
    : { enabled: false, adminsExempt: true, emojiEnabled: false };
}

export async function renderTopicStickerDeletePanel(chatId, threadId = 0, title = 'Group') {
  const cfg = await getTopicStickerDeleteCfg(chatId, threadId);
  return {
    text:
      `🎭 <b>TOPIC STICKER MUTE — ${escapeHtml(safeSlice(title, 32))}</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Topic ID:</b> <code>${threadId || 'General (0)'}</code>\n` +
      `• <b>Sticker Auto-Delete:</b> ${cfg.enabled ? '🟢 ON' : '⚪ OFF'}\n` +
      `• <b>Admins Exempt:</b> ${cfg.adminsExempt ? '🟢 YES' : '🔴 NO'}\n` +
      `• <b>Delete Custom Emoji-Only Msgs:</b> ${cfg.emojiEnabled ? '🟢 ON' : '⚪ OFF'}`,
    reply_markup: {
      inline_keyboard: [
        [
          { text: cfg.enabled ? '🔴 Turn OFF' : '🟢 Turn ON', callback_data: `stdel:${chatId}:${threadId}:tog` },
          { text: `Admins Exempt: ${cfg.adminsExempt ? 'ON' : 'OFF'}`, callback_data: `stdel:${chatId}:${threadId}:adm` },
        ],
        [
          { text: `Custom Emoji Filter: ${cfg.emojiEnabled ? 'ON' : 'OFF'}`, callback_data: `stdel:${chatId}:${threadId}:emj` },
        ],
      ],
    },
  };
}

// Live enforcement helper called by `moderation.js`!
export async function shouldDeleteByStickerModes(msg, { admin, approved }) {
  const chatId = msg.chat.id;
  const userId = msg.from?.id || 0;
  const threadId = msg.message_thread_id || 0;
  const isSticker = Boolean(msg.sticker);
  const hasCustomEmoji = Array.isArray(msg.entities) && msg.entities.some((e) => e.type === 'custom_emoji');

  if (!isSticker && !hasCustomEmoji) return false;
  if (msg.sender_chat) return false;

  // A. Check STICKER SILENCE v91 (strictly stickers only; always exempts Creator & Approved Members!)
  if (isSticker && !approved) {
    const mode = await getStickerSilenceMode(chatId);
    if (mode !== 'off') {
      const creator = admin ? await isGroupCreator(chatId, userId) : false;
      if (!creator) {
        if (mode === 'all') return true;
        if (mode === 'members_only' && !admin) return true;
        if (mode === 'admins_only' && admin) return true;
      }
    }
  }

  // B. Check Topic-Scoped Sticker Delete Mode (sticker_delete_mode.py)
  const tCfg = await getTopicStickerDeleteCfg(chatId, threadId);
  if (tCfg.enabled) {
    if (admin && tCfg.adminsExempt) return false;
    if (isSticker) return true;
    if (tCfg.emojiEnabled && hasCustomEmoji) return true;
  }

  return false;
}

// ==============================================================================
// 3. INTERACTIVE STICKER BAN MANAGER (File #114: sticker_ban_manager.py)
// ==============================================================================
export async function renderStickerBanManager(chatId, title = 'Group') {
  const rows = await db.select().from(bannedStickers).where(eq(bannedStickers.chatId, chatId)).all().catch(() => []);
  const lines = rows.slice(0, 15).map((r, i) => `${i + 1}. <code>${escapeHtml(r.setOrId)}</code>`);
  const kb = rows.slice(0, 8).map((r) => [
    { text: `🗑 Unban ${safeSlice(r.setOrId, 24)}`, callback_data: `stban:${chatId}:del:${safeSlice(r.setOrId, 40)}` },
  ]);
  if (rows.length) {
    kb.push([{ text: '🧹 Clear All Banned Stickers', callback_data: `stban:${chatId}:clear` }]);
  }
  kb.push([{ text: '⬅️ More Settings', callback_data: `adv:${chatId}:page:stickers` }]);
  return {
    text:
      `🚫 <b>STICKER BAN MANAGER (${rows.length}) — ${escapeHtml(safeSlice(title, 30))}</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      (lines.length ? lines.join('\n') : '<i>No banned sticker packs or IDs yet.</i>') +
      '\n\n<i>Reply to any sticker in group with <code>/addstickerban</code> to ban its pack/ID instantly.</i>',
    reply_markup: { inline_keyboard: kb },
  };
}

// ==============================================================================
// 4. SMART REACTIONS PRO GLOBAL PANEL (`srx:` — File #111)
// ==============================================================================
export async function renderSmartReactionsGlobalHub() {
  const grpRows = await db.select().from(groups).all().catch(() => []);
  let onCount = 0;
  for (const g of grpRows.slice(0, 20)) {
    if (parseBoolSetting(await getGroupSetting(g.id, 'smart_reactions_enabled', '0'), false)) onCount += 1;
  }
  return {
    text:
      '✨ <b>SMART REACTIONS PRO — GLOBAL CONTROL</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Active Groups:</b> <code>${onCount}/${grpRows.length}</code>\n` +
      '• <b>Cooldown:</b> <code>45s chat / 120s user</code>\n' +
      '<i>Toggle organic AI-style reactions across all approved groups at once:</i>',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '🟢 Enable ALL Groups', callback_data: 'srx:all:1' },
          { text: '🔴 Disable ALL Groups', callback_data: 'srx:all:0' },
        ],
        [{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }],
      ],
    },
  };
}

// ==============================================================================
// 5. STICKER STUDIO LAUNCHER (Files #117 & #119)
// ==============================================================================
export async function renderStickerStudioLauncher() {
  const studioUrl = (await getEnv('STICKER_STUDIO_URL', '')) || (await getEnv('MINIAPP_URL', ''));
  const kb = [];
  if (studioUrl && studioUrl.startsWith('https://')) {
    kb.push([{ text: '🎨 Launch Sticker & Font Studio', web_app: { url: studioUrl } }]);
  }
  kb.push([
    { text: '✨ Open /packs Manager', callback_data: 'pem:open' },
    { text: '⬅️ Back to Menu', callback_data: 'mpro:home' },
  ]);
  return {
    text:
      '🎨 <b>ELISHA STICKER &amp; FONT STUDIO PRO</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      '• <b>100+ Stylish Unicode Fonts:</b> <code>/font YourName</code>\n' +
      '• <b>Owner Sticker/Emoji Packs:</b> <code>/packs</code>\n' +
      '• <b>Group Sticker Controls:</b> <code>/stickersilence</code> · <code>/stickermute</code> · <code>/stickerban</code>',
    reply_markup: { inline_keyboard: kb },
  };
}

// ==============================================================================
// 6. PHASE 12 CALLBACK ROUTER (`stsil:`, `stdel:`, `stban:`, `srx:`)
// ==============================================================================
export async function handlePhase12Callback(cq) {
  const data = String(cq.data || '');
  const uid = cq.from?.id || 0;
  const owner = await isOwner(uid);
  const edit = async (v) => {
    await api.editMessageText({
      chat_id: cq.message.chat.id,
      message_id: cq.message.message_id,
      text: v.text,
      parse_mode: 'HTML',
      ...(v.reply_markup ? { reply_markup: v.reply_markup } : {}),
    }).catch(() => {});
  };

  if (data.startsWith('stsil:')) {
    const [, cidStr, mode] = data.split(':');
    const cid = Number(cidStr || 0);
    if (!cid || !(owner || (await isGroupCreator(cid, uid)))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner / Group Creator only!', show_alert: true }).catch(() => {});
      return true;
    }
    await kv.set(STSIL_KEY(cid), { mode, updatedAt: nowSec() }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Sticker Silence → ${mode.toUpperCase()}` }).catch(() => {});
    await edit(await renderStickerSilencePanel(cid, cq.message?.chat?.title || 'Group'));
    return true;
  }

  if (data.startsWith('stdel:')) {
    const [, cidStr, tidStr, act] = data.split(':');
    const cid = Number(cidStr || 0);
    const tid = Number(tidStr || 0);
    if (!cid || !(await isChatAdmin(cid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Admin only!', show_alert: true }).catch(() => {});
      return true;
    }
    const cfg = await getTopicStickerDeleteCfg(cid, tid);
    if (act === 'tog') cfg.enabled = !cfg.enabled;
    else if (act === 'adm') cfg.adminsExempt = !cfg.adminsExempt;
    else if (act === 'emj') cfg.emojiEnabled = !cfg.emojiEnabled;
    await kv.set(STDEL_KEY(cid, tid), cfg).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Updated Topic Sticker Mute ✅' }).catch(() => {});
    await edit(await renderTopicStickerDeletePanel(cid, tid, cq.message?.chat?.title || 'Group'));
    return true;
  }

  if (data.startsWith('stban:')) {
    const parts = data.split(':');
    const cid = Number(parts[1] || 0);
    const act = parts[2];
    if (!cid || !(await isChatAdmin(cid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Admin only!', show_alert: true }).catch(() => {});
      return true;
    }
    if (act === 'clear') {
      await safeRun(db.delete(bannedStickers).where(eq(bannedStickers.chatId, cid)));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Cleared all banned stickers 🧹' }).catch(() => {});
    } else if (act === 'del' && parts[3]) {
      const key = parts.slice(3).join(':');
      await safeRun(db.delete(bannedStickers).where(and(eq(bannedStickers.chatId, cid), eq(bannedStickers.setOrId, key))));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Unbanned ${key} ✅` }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderStickerBanManager(cid, cq.message?.chat?.title || 'Group'));
    return true;
  }

  if (data.startsWith('srx:')) {
    if (!owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
      return true;
    }
    const parts = data.split(':');
    if (parts[1] === 'all') {
      const val = parts[2] === '1' ? '1' : '0';
      const grpRows = await db.select().from(groups).all().catch(() => []);
      for (const g of grpRows.slice(0, 20)) {
        await setGroupSetting(g.id, 'smart_reactions_enabled', val);
      }
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: val === '1' ? '🟢 Enabled in all groups!' : '🔴 Disabled in all groups!' }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderSmartReactionsGlobalHub());
    return true;
  }

  return false;
}

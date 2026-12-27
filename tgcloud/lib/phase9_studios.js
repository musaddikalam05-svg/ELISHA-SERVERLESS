import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq } from 'sdk/db';
import { groups, promoCampaigns } from '../schema.js';
import {
  escapeHtml,
  isChatAdmin,
  isOwner,
  nowSec,
  safeKvDel,
  safeRun,
  safeSlice,
} from './config.js';
import { askElishaAi } from './ai_client.js';
import { getRealReplyUser } from './approve_perms.js';

const ELADM_STATE_KEY = (chatId, targetId) => `elisha:eladm:${chatId}:${targetId}`;
const QNOTIF_KEY = (chatId, mode) => `elisha:qnotif:${chatId}:${mode}`;
const QNOTIF_WIZ_KEY = (uid) => `elisha:qnotif_wiz:${uid}`;
const PROMO_WIZ_KEY = (uid) => `elisha:promo_wiz:${uid}`;
const POPHOTO_KEY = (scope) => `elisha:poll_opt_photos:${scope}`;
const POPHOTO_WIZ_KEY = (uid) => `elisha:pophoto_wiz:${uid}`;
const PACKS_KEY = 'elisha:premium_packs_v1';

export const ADMIN_PERMS = [
  ['can_manage_chat', 'Manage Group'],
  ['can_delete_messages', 'Delete Msgs'],
  ['can_restrict_members', 'Ban / Mute'],
  ['can_invite_users', 'Invite Users'],
  ['can_pin_messages', 'Pin Msgs'],
  ['can_change_info', 'Change Info'],
  ['can_manage_topics', 'Manage Topics'],
  ['can_manage_video_chats', 'Voice Chats'],
  ['can_promote_members', 'Add Admins'],
  ['is_anonymous', 'Anonymous'],
];

export const DEFAULT_QUIET_ON_CAPTION =
  '✨────────────────────────✨\n' +
  '🌙 <b>Quiet Hours Mode is now ACTIVE!</b>\n' +
  '<i>Focus on self-study &amp; revision — chat will automatically reopen after scheduled hours.</i> ✨\n' +
  '✨────────────────────────✨';

export async function clearPhase9Wizards(uid) {
  await safeKvDel(QNOTIF_WIZ_KEY(uid));
  await safeKvDel(PROMO_WIZ_KEY(uid));
  await safeKvDel(POPHOTO_WIZ_KEY(uid));
}

// ==============================================================================
// 1. OWNER-ONLY PROMOTE / DEMOTE ADMIN STUDIO (File #88: promote_admin.py)
// ==============================================================================
function defaultAdminPerms() {
  return {
    can_manage_chat: true,
    can_delete_messages: true,
    can_restrict_members: true,
    can_invite_users: true,
    can_pin_messages: true,
    can_change_info: false,
    can_manage_topics: false,
    can_manage_video_chats: true,
    can_promote_members: false,
    is_anonymous: false,
  };
}

export async function renderPromoteAdminPanel(chatId, targetId, targetName = '', customTitle = '') {
  const saved = (await kv.get(ELADM_STATE_KEY(chatId, targetId)).catch(() => null)) || {
    perms: defaultAdminPerms(),
    name: targetName || `User ${targetId}`,
    title: customTitle || '',
  };
  if (targetName) saved.name = targetName;
  if (customTitle) saved.title = customTitle;
  await kv.set(ELADM_STATE_KEY(chatId, targetId), saved, { ttl: 1800 }).catch(() => {});

  const p = saved.perms || defaultAdminPerms();
  const kb = [];
  for (let i = 0; i < ADMIN_PERMS.length; i += 2) {
    kb.push(
      ADMIN_PERMS.slice(i, i + 2).map(([key, label]) => ({
        text: `${p[key] ? '🟢' : '⚪'} ${label}`,
        callback_data: `eladm:tog:${chatId}:${targetId}:${key}`,
      }))
    );
  }
  kb.push([
    { text: '✅ Promote / Apply Rights', callback_data: `eladm:apply:${chatId}:${targetId}` },
    { text: '🚫 Demote Admin', callback_data: `eladm:demote:${chatId}:${targetId}` },
  ]);

  return {
    text:
      '👑 <b>ELISHA ADMIN RIGHTS MANAGER</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Target:</b> ${escapeHtml(safeSlice(saved.name, 36))} (<code>${targetId}</code>)\n` +
      (saved.title ? `• <b>Custom Title:</b> <code>${escapeHtml(safeSlice(saved.title, 16))}</code>\n` : '') +
      '\n<i>Toggle exact permissions below, then tap ✅ Promote / Apply Rights:</i>',
    reply_markup: { inline_keyboard: kb },
  };
}

export async function openPromoteAdminCommand(msg, arg, isDemote = false) {
  const chatId = msg.chat.id;
  const threadId = msg.message_thread_id || 0;
  const repUser = getRealReplyUser(msg);
  const parts = String(arg || '').split(/\s+/).filter(Boolean);
  let targetId = repUser?.id || 0;
  let targetName = repUser?.first_name || '';
  let customTitle = '';

  if (repUser) {
    customTitle = arg.trim().slice(0, 16);
  } else if (parts[0] && /^\d+$/.test(parts[0])) {
    targetId = Number(parts[0]);
    targetName = `User ${targetId}`;
    customTitle = parts.slice(1).join(' ').trim().slice(0, 16);
  }

  if (!targetId) {
    await api.sendMessage({
      chat_id: chatId,
      text: `👑 Reply to a member (or pass user_id): <code>/${isDemote ? 'demote_admin' : 'promote_admin'} [Custom Title]</code>`,
      parse_mode: 'HTML',
      ...(threadId ? { message_thread_id: threadId } : {}),
    });
    return;
  }

  if (isDemote) {
    const offPerms = { chat_id: chatId, user_id: targetId };
    for (const [k] of ADMIN_PERMS) offPerms[k] = false;
    try {
      await api.promoteChatMember(offPerms);
      await api.sendMessage({
        chat_id: chatId,
        text: `🚫 Demoted <b>${escapeHtml(safeSlice(targetName, 36))}</b> (<code>${targetId}</code>) back to regular member.`,
        parse_mode: 'HTML',
        ...(threadId ? { message_thread_id: threadId } : {}),
      });
    } catch (e) {
      await api.sendMessage({
        chat_id: chatId,
        text: `⚠️ Demote failed: ${escapeHtml(e?.message || 'Check ELISHA Add-Admins right')}`,
        parse_mode: 'HTML',
        ...(threadId ? { message_thread_id: threadId } : {}),
      });
    }
    return;
  }

  const v = await renderPromoteAdminPanel(chatId, targetId, targetName, customTitle);
  await api.sendMessage({
    chat_id: chatId,
    text: v.text,
    parse_mode: 'HTML',
    reply_markup: v.reply_markup,
    ...(threadId ? { message_thread_id: threadId } : {}),
  });
}

// ==============================================================================
// 2. CUSTOM QUIET HOURS ON-NOTIFICATION MANAGER (File #90: quiet_notif_custom.py)
// ==============================================================================
export async function getQuietNotifCaption(chatId, mode = 'night') {
  const saved = await kv.get(QNOTIF_KEY(chatId, mode)).catch(() => null);
  return saved && typeof saved === 'string' && saved.trim() ? saved.trim() : DEFAULT_QUIET_ON_CAPTION;
}

export async function renderQuietNotifPanel(chatId, mode = 'night') {
  const m = mode === 'day' ? 'day' : 'night';
  const label = m === 'night' ? '🌙 Night Mode' : '☀️ Class Mode';
  const cur = await getQuietNotifCaption(chatId, m);
  return {
    text:
      `🔔 <b>CUSTOM ON NOTIFICATION — ${label}</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `<b>Current Message:</b>\n${cur}\n\n` +
      '<i>Posted automatically when this Quiet Hours schedule activates:</i>',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '✏️ Edit Notification Text', callback_data: `qnotif:${chatId}:${m}:edit` },
          { text: '↺ Reset Default', callback_data: `qnotif:${chatId}:${m}:default` },
        ],
        [{ text: '⬅️ Back to Quiet Hours', callback_data: `settings_quiet:${chatId}` }],
      ],
    },
  };
}

// ==============================================================================
// 3. PROMO HUB CREATE CAMPAIGN + QUICK `/blast` TO ALL APPROVED GROUPS (Files #85–87)
// ==============================================================================
export async function startCreatePromoWizard(uid, chatId) {
  await kv.set(PROMO_WIZ_KEY(uid), { step: 'text', ts: nowSec() }, { ttl: 600 }).catch(() => {});
  await api.sendMessage({
    chat_id: chatId,
    text:
      '➕ <b>CREATE NEW PROMO CAMPAIGN</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      'Send your campaign in this format:\n' +
      '<code>Campaign Title | Your HTML promo text here</code>\n\n' +
      '<i>(Optional) Add a button on a new line:</i> <code>BTN: Join Now - https://t.me/Elisha_m_bot</code>\n' +
      '<i>Cancel anytime with /cancel.</i>',
    parse_mode: 'HTML',
  }).catch(() => {});
}

export async function runQuickGroupPromoBlast(ownerChatId, fromChatId, messageId) {
  const grpRows = await db.select().from(groups).all().catch(() => []);
  const approved = grpRows.filter((g) => g.isApproved !== false);
  let sent = 0;
  let failed = 0;
  for (const g of approved.slice(0, 25)) {
    try {
      await api.copyMessage({ chat_id: g.id, from_chat_id: fromChatId, message_id: messageId });
      sent += 1;
    } catch {
      failed += 1;
    }
  }
  await api.sendMessage({
    chat_id: ownerChatId,
    text: `🚀 <b>QUICK GROUP PROMO BLAST COMPLETE!</b>\n• <b>Sent:</b> <code>${sent}</code> approved group(s)\n• <b>Failed:</b> <code>${failed}</code>`,
    parse_mode: 'HTML',
  }).catch(() => {});
}

// ==============================================================================
// 4. POLL OPTION PHOTOS MANAGER (File #82: poll_option_photos.py)
// ==============================================================================
const PHOTO_SCOPES = {
  drip_practice: '💧 Drip Practice',
  all_day_quiz: '☀️ All-Day Quiz',
  live_quiz: '⚡ Live Quiz',
};

export async function renderPollOptionPhotosMenu(scope = '') {
  if (!scope || !PHOTO_SCOPES[scope]) {
    return {
      text: '🖼️ <b>POLL OPTION PHOTOS STUDIO</b>\n━━━━━━━━━━━━━━━━━━\nSelect a quiz engine to manage Option A–D photo cards:',
      reply_markup: {
        inline_keyboard: [
          [{ text: '💧 Drip Practice', callback_data: 'poll_option_photos_system:drip_practice' }],
          [{ text: '☀️ All-Day Quiz', callback_data: 'poll_option_photos_system:all_day_quiz' }],
          [{ text: '⚡ Live Quiz', callback_data: 'poll_option_photos_system:live_quiz' }],
          [{ text: '⬅️ Back to Quiz Hub', callback_data: 'menu_quiz_polls' }],
        ],
      },
    };
  }
  const map = (await kv.get(POPHOTO_KEY(scope)).catch(() => null)) || {};
  const kb = [1, 2, 3, 4].map((n) => [
    { text: `${map[String(n)] ? '🟢' : '⚪'} Upload Option ${n} Photo`, callback_data: `poll_option_photos_option:${scope}:${n}` },
    ...(map[String(n)] ? [{ text: `🗑 Remove #${n}`, callback_data: `poll_option_photos_remove:${scope}:${n}` }] : []),
  ]);
  kb.push([{ text: '⬅️ Back to Systems', callback_data: 'poll_option_photos_menu' }]);
  return {
    text: `🖼️ <b>OPTION PHOTOS — ${PHOTO_SCOPES[scope]}</b>\n━━━━━━━━━━━━━━━━━━\nTap any option slot to upload or remove its permanent Telegram photo:`,
    reply_markup: { inline_keyboard: kb },
  };
}

// ==============================================================================
// 5. OWNER PREMIUM STICKER / EMOJI PACK MANAGER (File #83: premium_pack_manager.py)
// ==============================================================================
export async function renderPremiumPacksPanel() {
  const packs = (await kv.get(PACKS_KEY).catch(() => null)) || [];
  const lines = packs.slice(0, 15).map((p, i) => `${i + 1}. <code>${escapeHtml(p.name)}</code> (${p.active ? '🟢 Active' : '⚪ Paused'})`);
  const kb = packs.slice(0, 8).map((p, i) => [
    { text: `${p.active ? '🟢' : '⚪'} ${safeSlice(p.name, 22)}`, callback_data: `pem:toggle:${i}` },
    { text: '🗑', callback_data: `pem:del:${i}` },
  ]);
  kb.push([{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }]);
  return {
    text:
      `✨ <b>ELISHA PREMIUM STICKER / EMOJI PACKS (${packs.length})</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      (lines.length ? lines.join('\n') : '<i>No saved packs yet.</i>') +
      '\n\n<b>Add Pack:</b> Reply to any sticker with <code>/packs add</code> or run <code>/packs add pack_short_name</code>.',
    reply_markup: { inline_keyboard: kb },
  };
}

const EMOJI_SETTINGS = 'elisha:pack_preferences';
export async function managePremiumPack(msg, cmd, arg) {
  const prefs = await kv.get(EMOJI_SETTINGS) || {};
  const value = arg.trim().toLowerCase();
  if (cmd === 'replaceemoji' && msg.chat.type !== 'private') return 'Use /replaceemoji in DM.';
  if (cmd === 'premiumreact' || cmd === 'premiumsticker' || (cmd === 'replaceemoji' && ['on','off'].includes(value))) {
    if (!['on','off'].includes(value)) return `Use /${cmd} on or /${cmd} off.`;
    prefs[cmd] = value === 'on';
    await kv.set(EMOJI_SETTINGS, prefs);
    return `/${cmd} is ${value}.`;
  }
  const reply = msg.reply_to_message;
  const packs = await kv.get(PACKS_KEY) || [];
  const name = (arg || reply?.sticker?.set_name || '').trim().replace(/^https?:\/\/t\.me\/(?:addstickers|addemoji)\//i, '').split(/[?#]/)[0];
  if (cmd === 'delpack') {
    const remaining = packs.filter(p => p.name.toLowerCase() !== value);
    if (remaining.length === packs.length) return 'Pack not found. Check /mypacks.';
    await kv.set(PACKS_KEY, remaining);
    return `Removed ${arg}.`;
  }
  let items = [];
  if (name && /^[a-zA-Z0-9_]{1,64}$/.test(name)) {
    const pack = await api.getStickerSet({ name }).catch(() => null);
    if (!pack?.stickers?.length) return 'Telegram could not load that sticker set.';
    items = pack.stickers;
  } else if (!name && reply) {
    const text = reply.text || reply.caption || '';
    items = (reply.entities || reply.caption_entities || []).filter(e => e.type === 'custom_emoji')
      .map(e => ({ emoji: text.slice(e.offset, e.offset + e.length), custom_emoji_id: e.custom_emoji_id }));
    if (reply.sticker) items.push(reply.sticker);
  }
  if (!items.length) return `Use /${cmd} PACK_SHORT_NAME or reply to a sticker or custom emoji.`;
  const custom = {}, stickers = new Set();
  for (const item of items) {
    if (!item.emoji || item.emoji.length > 24 || /[<>&]/.test(item.emoji)) continue;
    if (item.custom_emoji_id && /^\d+$/.test(item.custom_emoji_id)) custom[item.emoji] = String(item.custom_emoji_id);
    else if (item.file_id) stickers.add(item.emoji);
  }
  if (!Object.keys(custom).length && (cmd !== 'addpack' || !stickers.size)) return 'No matching emoji found in the pack.';
  const id = name || `reply_${reply.message_id}`;
  await kv.set(`elisha:pack:${id}`, { custom, stickers: [...stickers] });
  const other = packs.filter(p => p.name.toLowerCase() !== id.toLowerCase());
  await kv.set(PACKS_KEY, [{ name: id, active: true, addedAt: nowSec() }, ...other].slice(0,30));
  if (cmd === 'replaceemoji') await kv.set(EMOJI_SETTINGS, { ...prefs, replaceemoji: true });
  return `Added ${id} · ${Object.keys(custom).length} custom emoji · ${stickers.size} sticker tags.`;
}

// Like the Python sticker responder, react to an existing emoji in the answer
// instead of sending an unrelated second message.
export async function sendPackAwareAnswer(msg, params) {
  const packs = (await kv.get(PACKS_KEY) || []).filter(p => p.active);
  const prefs = await kv.get(EMOJI_SETTINGS) || {};
  const entities = [];
  let reaction;
  for (const pack of packs) {
    const data = await kv.get(`elisha:pack:${pack.name}`).catch(() => null);
    if (!data) continue;
    for (const [emoji,id] of Object.entries(data.custom)) {
      const offset = params.text.indexOf(emoji);
      if (offset < 0) continue;
      if (prefs.replaceemoji && entities.length < 80 && !entities.some(e => offset < e.offset + e.length && e.offset < offset + emoji.length)) {
        entities.push({ type: 'custom_emoji', offset, length: emoji.length, custom_emoji_id: id });
      }
      if (!reaction && prefs.premiumreact !== false) reaction = { type: 'custom_emoji', custom_emoji_id: id };
    }
    if (!reaction && prefs.premiumsticker !== false) {
      const emoji = data.stickers.find(e => !['🍑','😏'].includes(e) && params.text.includes(e));
      if (emoji) reaction = { type: 'emoji', emoji };
    }
  }
  if (entities.length) {
    entities.sort((a,b) => a.offset - b.offset);
    await api.sendMessage({ ...params, entities }).catch(error => {
      if (error?.code !== 400) throw error;
      return api.sendMessage(params);
    });
  } else await api.sendMessage(params);
  if (reaction && await kv.add(`elisha:pack_react:${msg.chat.id}`, true, { ttl: 45 })) {
    await api.setMessageReaction({ chat_id: msg.chat.id, message_id: msg.message_id, reaction: [reaction] }).catch(() => {});
  }
}

// ==============================================================================
// 6. CONSUME PHASE 9 WIZARDS (Quiet Notif, Promo Create, Poll Option Photo Upload)
// ==============================================================================
export async function tryConsumePhase9Wizard(msg) {
  if (!msg || !msg.from?.id) return false;
  const uid = msg.from.id;

  // Poll Option Photo upload (photo message!)
  const pWiz = await kv.get(POPHOTO_WIZ_KEY(uid)).catch(() => null);
  if (pWiz && pWiz.scope && pWiz.num) {
    const photos = msg.photo;
    if (Array.isArray(photos) && photos.length) {
      const fid = photos[photos.length - 1].file_id;
      const map = (await kv.get(POPHOTO_KEY(pWiz.scope)).catch(() => null)) || {};
      map[String(pWiz.num)] = fid;
      await kv.set(POPHOTO_KEY(pWiz.scope), map).catch(() => {});
      await safeKvDel(POPHOTO_WIZ_KEY(uid));
      const v = await renderPollOptionPhotosMenu(pWiz.scope);
      await api.sendMessage({ chat_id: msg.chat.id, text: `✅ Saved photo for <b>Option ${pWiz.num}</b>!\n\n${v.text}`, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
      return true;
    }
  }

  const raw = (msg.text || '').trim();
  if (!raw || raw.startsWith('/')) return false;

  // Custom Quiet Mode ON Notification text
  const qWiz = await kv.get(QNOTIF_WIZ_KEY(uid)).catch(() => null);
  if (qWiz && qWiz.chatId && qWiz.mode) {
    await safeKvDel(QNOTIF_WIZ_KEY(uid));
    await kv.set(QNOTIF_KEY(qWiz.chatId, qWiz.mode), raw.slice(0, 1200)).catch(() => {});
    const v = await renderQuietNotifPanel(qWiz.chatId, qWiz.mode);
    await api.sendMessage({ chat_id: msg.chat.id, text: `✅ Custom ON notification saved!\n\n${v.text}`, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  // Create Promo Campaign Wizard
  const prWiz = await kv.get(PROMO_WIZ_KEY(uid)).catch(() => null);
  if (prWiz && (await isOwner(uid))) {
    await safeKvDel(PROMO_WIZ_KEY(uid));
    const lines = raw.split('\n');
    let btnLine = '';
    const mainLines = [];
    for (const ln of lines) {
      if (/^BTN:\s*/i.test(ln.trim())) btnLine = ln.trim().replace(/^BTN:\s*/i, '');
      else mainLines.push(ln);
    }
    const joined = mainLines.join('\n').trim();
    const pipe = joined.indexOf('|');
    const title = pipe > 0 ? joined.slice(0, pipe).trim().slice(0, 50) : 'ELISHA Campaign';
    const bodyText = pipe > 0 ? joined.slice(pipe + 1).trim() : joined;
    const grpRows = await db.select().from(groups).all().catch(() => []);
    const targets = grpRows.filter((g) => g.isApproved !== false).map((g) => g.id);

    let button = null;
    if (btnLine && btnLine.includes(' - ')) {
      const idx = btnLine.indexOf(' - ');
      const bLbl = btnLine.slice(0, idx).trim();
      const bUrl = btnLine.slice(idx + 3).trim();
      if (bLbl && /^https?:\/\//i.test(bUrl)) button = { text: bLbl, url: bUrl };
    }

    const newId = Date.now() % 1000000;
    const dataObj = { name: title, text: bodyText, chat_ids: targets, interval_min: 180, ...(button ? { button } : {}) };
    await safeRun(
      db.insert(promoCampaigns).values({
        id: newId,
        enabled: true,
        nextRunTs: nowSec() + 180 * 60,
        dataJson: JSON.stringify(dataObj),
      })
    );
    const { renderInteractivePromoHub } = await import('./group_extras.js');
    const v = await renderInteractivePromoHub();
    await api.sendMessage({ chat_id: msg.chat.id, text: `✅ Created Campaign <b>#${newId}</b> (${escapeHtml(title)}) for <code>${targets.length}</code> approved groups!\n\n${v.text}`, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  return false;
}

// ==============================================================================
// 7. PHASE 9 CALLBACK ROUTER (`eladm:`, `qnotif:`, `poll_option_photos_`, `pem:`, `prm:new|del|ai`)
// ==============================================================================
export async function handlePhase9Callback(cq) {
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

  // Promote / Demote Admin (`eladm:*`) — Owner Only!
  if (data.startsWith('eladm:')) {
    if (!owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
      return true;
    }
    const parts = data.split(':');
    const act = parts[1];
    const cid = Number(parts[2] || 0);
    const tid = Number(parts[3] || 0);
    const st = (await kv.get(ELADM_STATE_KEY(cid, tid)).catch(() => null)) || { perms: defaultAdminPerms(), name: `User ${tid}`, title: '' };

    if (act === 'tog' && parts[4]) {
      const k = parts[4];
      st.perms[k] = !Boolean(st.perms[k]);
      await kv.set(ELADM_STATE_KEY(cid, tid), st, { ttl: 1800 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `${k}: ${st.perms[k] ? 'ON' : 'OFF'}` }).catch(() => {});
      await edit(await renderPromoteAdminPanel(cid, tid));
    } else if (act === 'apply') {
      try {
        await api.promoteChatMember({ chat_id: cid, user_id: tid, ...st.perms });
        if (st.title) {
          await api.setChatAdministratorCustomTitle({ chat_id: cid, user_id: tid, custom_title: st.title }).catch(() => {});
        }
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: '✅ Admin rights applied!', show_alert: true }).catch(() => {});
        await edit({ text: `👑 <b>Promoted / Updated Admin!</b>\n👤 ${escapeHtml(st.name)} (<code>${tid}</code>)${st.title ? `\n🏷️ Title: <code>${escapeHtml(st.title)}</code>` : ''}` });
      } catch (e) {
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: `❌ ${safeSlice(e?.message || 'Check bot Add-Admins right', 120)}`, show_alert: true }).catch(() => {});
      }
    } else if (act === 'demote') {
      const off = { chat_id: cid, user_id: tid };
      for (const [k] of ADMIN_PERMS) off[k] = false;
      try {
        await api.promoteChatMember(off);
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🚫 Demoted!', show_alert: true }).catch(() => {});
        await edit({ text: `🚫 Demoted <b>${escapeHtml(st.name)}</b> (<code>${tid}</code>) back to member.` });
      } catch (e) {
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: `❌ ${safeSlice(e?.message || 'Failed', 120)}`, show_alert: true }).catch(() => {});
      }
    }
    return true;
  }

  // Quiet Hours Custom ON Notification (`qnotif:{chatId}:{night|day}:open|edit|default`)
  if (data.startsWith('qnotif:')) {
    const [, cidStr, mode, act] = data.split(':');
    const cid = Number(cidStr || 0);
    if (!cid || !(await isChatAdmin(cid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Admin only!', show_alert: true }).catch(() => {});
      return true;
    }
    if (act === 'edit') {
      await kv.set(QNOTIF_WIZ_KEY(uid), { chatId: cid, mode, ts: nowSec() }, { ttl: 300 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({
        chat_id: cq.message.chat.id,
        text: `✏️ Send your custom HTML notification text for <b>${mode === 'night' ? '🌙 Night Mode' : '☀️ Class Mode'}</b> ON:\n<i>(Cancel: /cancel)</i>`,
        parse_mode: 'HTML',
      }).catch(() => {});
    } else if (act === 'default') {
      await safeKvDel(QNOTIF_KEY(cid, mode));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Reset to default ✅' }).catch(() => {});
      await edit(await renderQuietNotifPanel(cid, mode));
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderQuietNotifPanel(cid, mode));
    }
    return true;
  }

  // Poll Option Photos (`poll_option_photos_*`)
  if (data.startsWith('poll_option_photos_')) {
    if (!owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    if (data === 'poll_option_photos_menu') {
      await edit(await renderPollOptionPhotosMenu(''));
    } else if (data.startsWith('poll_option_photos_system:')) {
      await edit(await renderPollOptionPhotosMenu(data.split(':')[1]));
    } else if (data.startsWith('poll_option_photos_option:')) {
      const [, scope, num] = data.split(':');
      await kv.set(POPHOTO_WIZ_KEY(uid), { scope, num: Number(num), ts: nowSec() }, { ttl: 300 }).catch(() => {});
      await api.sendMessage({ chat_id: cq.message.chat.id, text: `📸 Send a <b>Photo</b> for <b>${PHOTO_SCOPES[scope] || scope} — Option ${num}</b> (or /cancel):`, parse_mode: 'HTML' }).catch(() => {});
    } else if (data.startsWith('poll_option_photos_remove:')) {
      const [, scope, num] = data.split(':');
      const map = (await kv.get(POPHOTO_KEY(scope)).catch(() => null)) || {};
      delete map[String(num)];
      await kv.set(POPHOTO_KEY(scope), map).catch(() => {});
      await edit(await renderPollOptionPhotosMenu(scope));
    }
    return true;
  }

  // Premium Pack Manager (`pem:*`)
  if (data.startsWith('pem:')) {
    if (!owner) return true;
    const [, act, idxStr] = data.split(':');
    const packs = (await kv.get(PACKS_KEY).catch(() => null)) || [];
    const idx = Number(idxStr || 0);
    if (act === 'toggle' && packs[idx]) {
      packs[idx].active = !packs[idx].active;
      await kv.set(PACKS_KEY, packs).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Toggled ✅' }).catch(() => {});
    } else if (act === 'del' && packs[idx]) {
      packs.splice(idx, 1);
      await kv.set(PACKS_KEY, packs).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Deleted 🗑' }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderPremiumPacksPanel());
    return true;
  }

  // Promo Hub Pro extensions (`prm:new`, `prm:del:{id}`, `prm:ai:{id}`)
  if (data === 'prm:new' || data.startsWith('prm:del:') || data.startsWith('prm:ai:')) {
    if (!owner) return true;
    if (data === 'prm:new') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await startCreatePromoWizard(uid, cq.message.chat.id);
      return true;
    }
    const [, act, idStr] = data.split(':');
    const cid = Number(idStr || 0);
    if (act === 'del') {
      await safeRun(db.delete(promoCampaigns).where(eq(promoCampaigns.id, cid)));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🗑 Deleted Campaign #${cid}` }).catch(() => {});
      const { renderInteractivePromoHub } = await import('./group_extras.js');
      await edit(await renderInteractivePromoHub());
      return true;
    }
    if (act === 'ai') {
      const c = await db.select().from(promoCampaigns).where(eq(promoCampaigns.id, cid)).get().catch(() => null);
      if (!c) return true;
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '✨ Generating AI Hinglish variant...' }).catch(() => {});
      let d = {};
      try { d = JSON.parse(c.dataJson || '{}'); } catch {}
      const ai = await askElishaAi({
        chatId: uid,
        userName: 'Owner',
        prompt: `Rewrite this Telegram NEET/JEE study promo into a super engaging, crisp 3-line Hinglish variant (keep links intact): ${d.text || d.message || ''}`,
        mode: 'group',
        maxTokens: 280,
      });
      if (ai?.text) {
        d.text = ai.text;
        await safeRun(db.update(promoCampaigns).set({ dataJson: JSON.stringify(d) }).where(eq(promoCampaigns.id, cid)));
        await api.sendMessage({ chat_id: cq.message.chat.id, text: `✨ <b>AI Variant Saved for #${cid}:</b>\n\n${escapeHtml(ai.text)}`, parse_mode: 'HTML' }).catch(() => {});
      }
      return true;
    }
  }

  return false;
}

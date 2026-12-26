import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq } from 'sdk/db';
import { groups, users, quietModeSettings, totalSilenceSettings } from '../schema.js';
import {
  canManageGroupSettings,
  escapeHtml,
  isOwner,
  nowSec,
  safeKvDel,
  safeRun,
  safeSlice,
} from './config.js';
import { getTrackedGroupMembers } from './phase6_studios.js';

const DP4_WIZ_KEY = (uid) => `elisha:dp4_wiz:${uid}`;
const MENTION_STATE_KEY = (uid) => `elisha:dp4_mention:${uid}`;

export async function clearDeepP4Wizards(uid) {
  await safeKvDel(DP4_WIZ_KEY(uid));
  await safeKvDel(MENTION_STATE_KEY(uid));
}

async function getApprovedGroups() {
  const rows = await db.select().from(groups).all().catch(() => []);
  return rows.filter((g) => g.isApproved !== false).slice(0, 20);
}

async function getTrackedMemberCards(chatId) {
  const list = await getTrackedGroupMembers(chatId);
  if (Array.isArray(list) && list.length) {
    return list.slice(0, 30).map((m) => ({
      id: Number(m.id || m.userId || 0),
      name: String(m.name || m.firstName || `User ${m.id || ''}`).trim(),
      username: String(m.username || '').trim(),
    })).filter((m) => m.id > 0);
  }
  const uRows = await db.select().from(users).limit(20).all().catch(() => []);
  return uRows.map((u) => ({
    id: Number(u.id),
    name: String(u.firstName || `User ${u.id}`),
    username: String(u.username || ''),
  }));
}

function memberLabel(m) {
  const n = safeSlice(m.name || `User ${m.id}`, 18);
  return m.username ? `👤 ${n} (@${safeSlice(m.username, 12)})` : `👤 ${n} [${m.id}]`;
}

// 1. MANUAL MESSAGE STUDIO (`manual_message_start`, `manual_group:`)
export async function renderManualMessageHome() {
  const grpList = await getApprovedGroups();
  if (!grpList.length) {
    return {
      text: '📢 <b>Send Message</b>\n\n🙂‍↔️ No approved groups available.',
      reply_markup: { inline_keyboard: [[{ text: '🏠 Main Menu', callback_data: 'mpro:home' }]] },
    };
  }
  const kb = grpList.slice(0, 12).map((g) => [
    { text: `👥 ${safeSlice(g.title || String(g.id), 32)}`, callback_data: `manual_group:${g.id}` },
  ]);
  kb.push([{ text: '📊 Send Normal Poll', callback_data: 'manual_poll_start' }]);
  kb.push([{ text: '📢 Mention User', callback_data: 'manual_mention_start' }]);
  kb.push([{ text: '📢 Mention Participants', callback_data: 'manual_mention_all_start' }]);
  kb.push([{ text: '🙂‍↔️ Cancel', callback_data: 'manual_cancel' }]);

  return {
    text:
      '📢 <b>Send Message &amp; Group Composer</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      'Choose a group to send a direct message/media, or launch Poll / Mention tools below:',
    reply_markup: { inline_keyboard: kb },
  };
}

// 2. SEND NORMAL POLL (`manual_poll_start`, `poll_group:`, `manual_poll_count:`)
async function renderPollGroupPicker() {
  const grpList = await getApprovedGroups();
  const kb = grpList.slice(0, 12).map((g) => [
    { text: `👥 ${safeSlice(g.title || String(g.id), 32)}`, callback_data: `poll_group:${g.id}` },
  ]);
  kb.push([{ text: '🙂‍↔️ Cancel', callback_data: 'poll_cancel' }]);
  return {
    text: '📊 <b>Send Normal Poll</b>\n\n🔒 Owner-only\n\nSelect the group:',
    reply_markup: { inline_keyboard: kb },
  };
}

function renderPollOptionCountPicker(question) {
  const kb = [];
  let row = [];
  for (let c = 2; c <= 10; c++) {
    row.push({ text: `${c} Options`, callback_data: `manual_poll_count:${c}` });
    if (row.length === 3) {
      kb.push(row);
      row = [];
    }
  }
  if (row.length) kb.push(row);
  kb.push([{ text: '🙂‍↔️ Cancel', callback_data: 'poll_cancel' }]);
  return {
    text: `📊 <b>Poll question saved.</b>\n<i>${escapeHtml(safeSlice(question, 160))}</i>\n\nHow many options do you want?`,
    reply_markup: { inline_keyboard: kb },
  };
}

// 3. MENTION USER & MENTION PARTICIPANTS (`mention_*`, `mentionall_*`)
async function renderMentionGroupPicker(isAll = false) {
  const grpList = await getApprovedGroups();
  const pref = isAll ? 'mentionall_group' : 'mention_group';
  const kb = grpList.slice(0, 12).map((g) => [
    { text: `👥 ${safeSlice(g.title || String(g.id), 32)}`, callback_data: `${pref}:${g.id}` },
  ]);
  kb.push([{ text: '🙂‍↔️ Cancel', callback_data: isAll ? 'mentionall_cancel' : 'mention_cancel' }]);
  return {
    text: isAll
      ? '📢 <b>Mention Participants</b>\n\nSelect the group:'
      : '📢 <b>Mention User</b>\n\nSelect the group:',
    reply_markup: { inline_keyboard: kb },
  };
}

function renderMentionModePicker(gid) {
  return {
    text: `📢 <b>Mention User</b> (Group <code>${gid}</code>)\n\nChoose mode:`,
    reply_markup: {
      inline_keyboard: [
        [{ text: '👤 Select 1 User', callback_data: 'mention_mode:single' }],
        [{ text: '👥 Select Multiple Users', callback_data: 'mention_mode:multiple' }],
        [{ text: '🙂‍↔️ Cancel', callback_data: 'mention_mode:cancel' }],
      ],
    },
  };
}

async function renderMentionSingleList(gid) {
  const members = await getTrackedMemberCards(gid);
  const kb = members.slice(0, 16).map((m) => [
    { text: memberLabel(m), callback_data: `mention_user:${m.id}` },
  ]);
  kb.push([{ text: '⬅️ Back', callback_data: 'mention_users_back' }]);
  return {
    text: '👤 <b>Select 1 User</b>\n\nChoose a member:',
    reply_markup: { inline_keyboard: kb },
  };
}

async function renderMentionMultiList(gid, selectedIds = []) {
  const members = await getTrackedMemberCards(gid);
  const sel = new Set(selectedIds.map(Number));
  const kb = members.slice(0, 16).map((m) => {
    const picked = sel.has(m.id);
    const base = memberLabel(m).replace(/^👤\s*/, '');
    return [{ text: `${picked ? '☑️' : '☐'} ${base}`, callback_data: `mention_multi:${m.id}` }];
  });
  kb.push([{ text: '🔄 Refresh Members', callback_data: 'mention_multi:refresh' }]);
  kb.push([
    { text: `✅ Done (${sel.size})`, callback_data: 'mention_multi:done' },
    { text: '⬅️ Back', callback_data: 'mention_multi:back' },
  ]);
  return {
    text: `👥 <b>Select Multiple Users</b>\n\nSelected: <code>${sel.size}</code>\nTap users to select/deselect them:`,
    reply_markup: { inline_keyboard: kb },
  };
}

// 4. DELETE TRACKED BOT MESSAGES (`delete_bot_message`, `delmsg_group:`, `delmsg:`)
export async function renderDeleteBotGroupPicker() {
  const grpList = await getApprovedGroups();
  const kb = grpList.slice(0, 14).map((g) => [
    { text: `🗑️ ${safeSlice(g.title || String(g.id), 36)}`, callback_data: `delmsg_group:${g.id}` },
  ]);
  kb.push([{ text: '🙂‍↔️ Cancel', callback_data: 'delmsg_cancel' }]);
  return {
    text: '🗑️ <b>Delete Bot Message</b>\n\nSelect Group:',
    reply_markup: { inline_keyboard: kb },
  };
}

async function renderTrackedBotMessagesList(gid) {
  const [g, list] = await Promise.all([
    db.select().from(groups).where(eq(groups.id, gid)).get().catch(() => null),
    kv.get(`elisha:bot_msgs:${gid}`).catch(() => null),
  ]);
  const msgs = Array.isArray(list) ? list : [];
  if (!msgs.length) {
    return {
      text: `🗑️ <b>Delete Bot Message</b>\nGroup: <b>${escapeHtml(g?.title || String(gid))}</b>\n\n🙂‍↔️ No tracked bot messages found yet.\n<i>New bot messages sent in this group are tracked automatically.</i>`,
      reply_markup: { inline_keyboard: [[{ text: '⬅️ Back', callback_data: 'delete_bot_message' }]] },
    };
  }
  const kb = msgs.slice(0, 15).map((m) => [
    { text: `🗑️ #${m.id} · ${safeSlice(m.text || 'Media / message', 36)}`, callback_data: `delmsg:${gid}:${m.id}` },
  ]);
  kb.push([{ text: '⬅️ Back', callback_data: 'delete_bot_message' }]);
  return {
    text: `🗑️ <b>Select tracked bot message</b>\n\nGroup: <b>${escapeHtml(g?.title || String(gid))}</b> (<code>${msgs.length}</code> tracked)`,
    reply_markup: { inline_keyboard: kb },
  };
}

// 5. GROUP AUTO-DELETE & MUTE/UNMUTE + QUIET MODE QUICK SWITCHERS
export async function renderGroupAutoDeleteList() {
  const grpList = await getApprovedGroups();
  if (!grpList.length) {
    return {
      text: '🔇 <b>Group Auto-Delete</b>\n\nNo approved groups are currently available.',
      reply_markup: { inline_keyboard: [[{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }]] },
    };
  }
  const kb = grpList.slice(0, 14).map((g) => [
    { text: `${g.muteEnabled ? '🟢 ON' : '🔴 OFF'} · ${safeSlice(g.title || String(g.id), 28)}`, callback_data: `group_mute:${g.id}` },
  ]);
  kb.push([{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }]);
  return {
    text:
      '🔇 <b>Group Auto-Delete / General Mute</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      'Tap any group to toggle General Mute / Auto-Delete live:',
    reply_markup: { inline_keyboard: kb },
  };
}

async function renderGroupMuteOrUnmutePicker(mode = 'mute') {
  const grpList = await getApprovedGroups();
  const isUnmute = mode === 'unmute';
  const kb = grpList.slice(0, 12).map((g) => [
    {
      text: `${isUnmute ? '🔊 Unmute' : '🔇 Mute'} · ${safeSlice(g.title || String(g.id), 26)}`,
      callback_data: `${isUnmute ? 'group_unmute' : 'group_mute'}:${g.id}`,
    },
  ]);
  kb.push([{ text: '⬅️ Back to Live Quiz', callback_data: 'menu_live_quiz' }]);
  return {
    text: isUnmute ? '🔊 <b>Select Group to Unmute</b>:' : '🔇 <b>Select Group to Mute</b>:',
    reply_markup: { inline_keyboard: kb },
  };
}

async function renderQuickModesPanel(gid) {
  const [g, qm] = await Promise.all([
    db.select().from(groups).where(eq(groups.id, gid)).get().catch(() => null),
    db.select().from(quietModeSettings).where(eq(quietModeSettings.chatId, gid)).get().catch(() => null),
  ]);
  const nightOn = Boolean(qm?.nightEnabled);
  const classOn = Boolean(qm?.dayEnabled);
  return {
    text:
      `🕘 <b>QUIET MODES — ${escapeHtml(safeSlice(g?.title || String(gid), 32))}</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• 🌙 <b>Night Mode:</b> ${nightOn ? '🟢 ON' : '⚪ OFF'}\n` +
      `• ☀️ <b>Class Mode:</b> ${classOn ? '🟢 ON' : '⚪ OFF'}`,
    reply_markup: {
      inline_keyboard: [
        [
          { text: '🌙 Night Mode ON', callback_data: `mode_night_on:${gid}` },
          { text: '🌙 Night Mode OFF', callback_data: `mode_night_off:${gid}` },
        ],
        [
          { text: '☀️ Class Mode ON', callback_data: `mode_class_on:${gid}` },
          { text: '☀️ Class Mode OFF', callback_data: `mode_class_off:${gid}` },
        ],
        [{ text: '🏠 Dashboard', callback_data: `settings_group:${gid}` }],
      ],
    },
  };
}

// 6. CONSUME DEEP PHASE 4 DM WIZARDS
export async function tryConsumeDeepP4Wizard(msg) {
  if (!msg || msg.chat?.type !== 'private' || !msg.from?.id) return false;
  const uid = msg.from.id;
  if (!(await isOwner(uid))) return false;
  const wiz = await kv.get(DP4_WIZ_KEY(uid)).catch(() => null);
  if (!wiz || !wiz.kind) return false;

  const raw = (msg.text || msg.caption || '').trim();
  if (raw.toLowerCase() === 'cancel' || raw.startsWith('/cancel')) {
    await clearDeepP4Wizards(uid);
    await api.sendMessage({ chat_id: msg.chat.id, text: '✅ Cancelled.' }).catch(() => {});
    return true;
  }

  if (wiz.kind === 'manual_send' && wiz.gid) {
    await clearDeepP4Wizards(uid);
    try {
      await api.copyMessage({ chat_id: Number(wiz.gid), from_chat_id: msg.chat.id, message_id: msg.message_id });
      await api.sendMessage({ chat_id: msg.chat.id, text: `✅ Message sent to group <code>${wiz.gid}</code>!`, parse_mode: 'HTML' }).catch(() => {});
    } catch (e) {
      await api.sendMessage({ chat_id: msg.chat.id, text: `⚠️ Failed: ${escapeHtml(e?.message || 'err')}`, parse_mode: 'HTML' }).catch(() => {});
    }
    return true;
  }

  if (!raw || raw.startsWith('/')) return false;

  if (wiz.kind === 'poll_q' && wiz.gid) {
    await kv.set(DP4_WIZ_KEY(uid), { kind: 'poll_count_wait', gid: Number(wiz.gid), question: raw.slice(0, 290), ts: nowSec() }, { ttl: 600 }).catch(() => {});
    const v = renderPollOptionCountPicker(raw);
    await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  if (wiz.kind === 'poll_opts' && wiz.gid && wiz.question) {
    await clearDeepP4Wizards(uid);
    const opts = raw
      .split('\n')
      .map((l) => l.trim())
      .filter(Boolean)
      .slice(0, Math.min(10, Number(wiz.count || 10)));
    if (opts.length < 2) {
      await api.sendMessage({ chat_id: msg.chat.id, text: '⚠️ Need at least 2 options (1 per line).' }).catch(() => {});
      return true;
    }
    try {
      await api.sendPoll({
        chat_id: Number(wiz.gid),
        question: String(wiz.question).slice(0, 295),
        options: opts.map((o) => ({ text: o.slice(0, 96) })),
        is_anonymous: false,
      });
      await api.sendMessage({ chat_id: msg.chat.id, text: `✅ Poll posted to group <code>${wiz.gid}</code> with <code>${opts.length}</code> options!`, parse_mode: 'HTML' }).catch(() => {});
    } catch (e) {
      await api.sendMessage({ chat_id: msg.chat.id, text: `⚠️ Poll failed: ${escapeHtml(e?.message || 'err')}`, parse_mode: 'HTML' }).catch(() => {});
    }
    return true;
  }

  if (wiz.kind === 'mention_text' && wiz.gid && Array.isArray(wiz.targets)) {
    await clearDeepP4Wizards(uid);
    const tags = wiz.targets.map((t) => `<a href="tg://user?id=${t.id}">${escapeHtml(safeSlice(t.name || 'Member', 24))}</a>`).join(' · ');
    try {
      await api.sendMessage({ chat_id: Number(wiz.gid), text: `${tags}\n\n${raw}`, parse_mode: 'HTML' });
      await api.sendMessage({ chat_id: msg.chat.id, text: `✅ Mentioned <code>${wiz.targets.length}</code> member(s) in group <code>${wiz.gid}</code>!`, parse_mode: 'HTML' }).catch(() => {});
    } catch (e) {
      await api.sendMessage({ chat_id: msg.chat.id, text: `⚠️ Mention failed: ${escapeHtml(e?.message || 'err')}`, parse_mode: 'HTML' }).catch(() => {});
    }
    return true;
  }

  if (wiz.kind === 'mentionall_text' && wiz.gid) {
    await clearDeepP4Wizards(uid);
    const members = await getTrackedMemberCards(Number(wiz.gid));
    let sentChunks = 0;
    for (let i = 0; i < members.slice(0, 35).length; i += 5) {
      const chunk = members.slice(i, i + 5);
      const tags = chunk.map((m) => `<a href="tg://user?id=${m.id}">${escapeHtml(safeSlice(m.name, 18))}</a>`).join(' · ');
      await api.sendMessage({
        chat_id: Number(wiz.gid),
        text: i === 0 ? `📢 <b>${escapeHtml(safeSlice(raw, 400))}</b>\n\n${tags}` : tags,
        parse_mode: 'HTML',
      }).catch(() => {});
      sentChunks += 1;
    }
    await api.sendMessage({
      chat_id: msg.chat.id,
      text: `✅ Tagged <code>${Math.min(35, members.length)}</code> participant(s) across <code>${sentChunks}</code> wave(s) in <code>${wiz.gid}</code>!`,
      parse_mode: 'HTML',
    }).catch(() => {});
    return true;
  }

  return false;
}

// 7. DEEP PHASE 4 MASTER CALLBACK ROUTER
const DP4_EXACT = new Set([
  'manual_message_start', 'manual_cancel', 'manual_poll_start', 'poll_cancel',
  'manual_mention_start', 'mention_cancel', 'mention_users_back',
  'manual_mention_all_start', 'mentionall_cancel',
  'delete_bot_message', 'delmsg_cancel',
  'menu_group_mute', 'group_mute_select', 'group_unmute_select',
]);
const DP4_PREFIXES = [
  'manual_group:', 'poll_group:', 'manual_poll_count:',
  'mention_group:', 'mention_mode:', 'mention_user:', 'mention_multi:', 'mentionall_group:',
  'delmsg_group:', 'delmsg:',
  'group_mute:', 'group_unmute:',
  'mode_group:', 'mode_night_on:', 'mode_night_off:', 'mode_class_on:', 'mode_class_off:',
];

export async function handleDeepP4ManualDelCallback(cq) {
  const data = String(cq.data || '');
  if (!DP4_EXACT.has(data) && !DP4_PREFIXES.some((p) => data.startsWith(p))) return false;

  const uid = cq.from?.id || 0;
  const owner = await isOwner(uid);
  const edit = async (v) => {
    await api.editMessageText({
      chat_id: cq.message.chat.id,
      message_id: cq.message.message_id,
      text: v.text,
      parse_mode: 'HTML',
      ...(v.reply_markup ? { reply_markup: v.reply_markup } : {}),
      disable_web_page_preview: true,
    }).catch(() => {});
  };

  if (data.startsWith('mode_')) {
    const parts = data.split(':');
    const act = parts[0];
    const gid = Number(parts[1] || 0);
    if (!gid || !(await canManageGroupSettings(gid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Admin only!', show_alert: true }).catch(() => {});
      return true;
    }
    if (act !== 'mode_group') {
      const cur = (await db.select().from(quietModeSettings).where(eq(quietModeSettings.chatId, gid)).get().catch(() => null)) || {
        chatId: gid, dayEnabled: false, dayStartMinute: 540, dayEndMinute: 1020, nightEnabled: false, nightStartMinute: 1380, nightEndMinute: 360, lastState: 'open', updatedAt: 0,
      };
      const patch =
        act === 'mode_night_on' ? { nightEnabled: true }
        : act === 'mode_night_off' ? { nightEnabled: false }
        : act === 'mode_class_on' ? { dayEnabled: true }
        : { dayEnabled: false };
      const next = { ...cur, ...patch, chatId: gid, updatedAt: nowSec() };
      await safeRun(db.insert(quietModeSettings).values(next).onConflictDoUpdate({ target: quietModeSettings.chatId, set: next }));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Mode updated ✅' }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderQuickModesPanel(gid));
    return true;
  }

  if (!owner) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
    return true;
  }

  if (['manual_cancel', 'poll_cancel', 'mention_cancel', 'mentionall_cancel', 'delmsg_cancel', 'mention_mode:cancel'].includes(data)) {
    await clearDeepP4Wizards(uid);
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Cancelled' }).catch(() => {});
    await edit({ text: '✅ Action cancelled.', reply_markup: { inline_keyboard: [[{ text: '🏠 Main Menu', callback_data: 'mpro:home' }]] } });
    return true;
  }

  if (data === 'manual_message_start') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderManualMessageHome());
    return true;
  }
  if (data.startsWith('manual_group:')) {
    const gid = Number(data.split(':')[1] || 0);
    await kv.set(DP4_WIZ_KEY(uid), { kind: 'manual_send', gid, ts: nowSec() }, { ttl: 600 }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit({
      text: `📢 <b>Target Group:</b> <code>${gid}</code>\n\nNow send any <b>text, photo, video, sticker, or document</b> in this DM — ELISHA will post it straight to the group!\n<i>(Send <code>cancel</code> to abort)</i>`,
      reply_markup: { inline_keyboard: [[{ text: '🙂‍↔️ Cancel', callback_data: 'manual_cancel' }]] },
    });
    return true;
  }

  if (data === 'manual_poll_start') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderPollGroupPicker());
    return true;
  }
  if (data.startsWith('poll_group:')) {
    const gid = Number(data.split(':')[1] || 0);
    await kv.set(DP4_WIZ_KEY(uid), { kind: 'poll_q', gid, ts: nowSec() }, { ttl: 600 }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit({
      text: `📊 <b>Send Normal Poll — Group <code>${gid}</code></b>\n\nSend the <b>poll question</b> now (or <code>cancel</code>):`,
      reply_markup: { inline_keyboard: [[{ text: '🙂‍↔️ Cancel', callback_data: 'poll_cancel' }]] },
    });
    return true;
  }
  if (data.startsWith('manual_poll_count:')) {
    const cnt = Math.max(2, Math.min(10, Number(data.split(':')[1] || 4)));
    const cur = await kv.get(DP4_WIZ_KEY(uid)).catch(() => null);
    if (!cur || !cur.gid || !cur.question) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Session expired — start again.', show_alert: true }).catch(() => {});
      return true;
    }
    await kv.set(DP4_WIZ_KEY(uid), { kind: 'poll_opts', gid: cur.gid, question: cur.question, count: cnt, ts: nowSec() }, { ttl: 600 }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit({
      text: `📊 <b>Send ${cnt} Poll Options</b>\nPaste <b>${cnt} lines</b> (1 option per line) in your next DM message:`,
      reply_markup: { inline_keyboard: [[{ text: '🙂‍↔️ Cancel', callback_data: 'poll_cancel' }]] },
    });
    return true;
  }

  if (data === 'manual_mention_start' || data === 'manual_mention_all_start') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderMentionGroupPicker(data === 'manual_mention_all_start'));
    return true;
  }
  if (data.startsWith('mentionall_group:')) {
    const gid = Number(data.split(':')[1] || 0);
    await kv.set(DP4_WIZ_KEY(uid), { kind: 'mentionall_text', gid, ts: nowSec() }, { ttl: 600 }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit({
      text: `📢 <b>Mention Participants — Group <code>${gid}</code></b>\n\nSend the message text to tag tracked participants in safe 5-user waves:`,
      reply_markup: { inline_keyboard: [[{ text: '🙂‍↔️ Cancel', callback_data: 'mentionall_cancel' }]] },
    });
    return true;
  }
  if (data.startsWith('mention_group:')) {
    const gid = Number(data.split(':')[1] || 0);
    await kv.set(MENTION_STATE_KEY(uid), { gid, selected: [] }, { ttl: 900 }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(renderMentionModePicker(gid));
    return true;
  }
  if (data === 'mention_users_back' || data === 'mention_multi:back') {
    const st = await kv.get(MENTION_STATE_KEY(uid)).catch(() => null);
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(st?.gid ? renderMentionModePicker(st.gid) : await renderMentionGroupPicker(false));
    return true;
  }
  if (data === 'mention_mode:single' || data === 'mention_mode:multiple') {
    const st = await kv.get(MENTION_STATE_KEY(uid)).catch(() => null);
    if (!st?.gid) return true;
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    if (data === 'mention_mode:single') {
      await edit(await renderMentionSingleList(st.gid));
    } else {
      st.selected = [];
      await kv.set(MENTION_STATE_KEY(uid), st, { ttl: 900 }).catch(() => {});
      await edit(await renderMentionMultiList(st.gid, []));
    }
    return true;
  }
  if (data.startsWith('mention_user:')) {
    const tid = Number(data.split(':')[1] || 0);
    const st = await kv.get(MENTION_STATE_KEY(uid)).catch(() => null);
    if (!st?.gid || !tid) return true;
    const members = await getTrackedMemberCards(st.gid);
    const hit = members.find((m) => m.id === tid) || { id: tid, name: `User ${tid}` };
    await kv.set(DP4_WIZ_KEY(uid), { kind: 'mention_text', gid: st.gid, targets: [hit], ts: nowSec() }, { ttl: 600 }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit({
      text: `👤 <b>Mentioning ${escapeHtml(hit.name)}</b> in <code>${st.gid}</code>\n\nNow send your message text:`,
      reply_markup: { inline_keyboard: [[{ text: '🙂‍↔️ Cancel', callback_data: 'mention_cancel' }]] },
    });
    return true;
  }
  if (data.startsWith('mention_multi:')) {
    const sub = data.split(':')[1];
    const st = await kv.get(MENTION_STATE_KEY(uid)).catch(() => null);
    if (!st?.gid) return true;
    const sel = new Set((st.selected || []).map(Number));
    if (sub === 'done') {
      if (!sel.size) {
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Select at least 1 user first!', show_alert: true }).catch(() => {});
        return true;
      }
      const members = await getTrackedMemberCards(st.gid);
      const targets = [...sel].map((id) => members.find((m) => m.id === id) || { id, name: `User ${id}` });
      await kv.set(DP4_WIZ_KEY(uid), { kind: 'mention_text', gid: st.gid, targets, ts: nowSec() }, { ttl: 600 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit({
        text: `👥 <b>Mentioning ${targets.length} Member(s)</b> in <code>${st.gid}</code>\n\nNow send your message text:`,
        reply_markup: { inline_keyboard: [[{ text: '🙂‍↔️ Cancel', callback_data: 'mention_cancel' }]] },
      });
      return true;
    }
    if (sub !== 'refresh' && /^\d+$/.test(sub)) {
      const id = Number(sub);
      if (sel.has(id)) sel.delete(id);
      else sel.add(id);
      st.selected = [...sel];
      await kv.set(MENTION_STATE_KEY(uid), st, { ttl: 900 }).catch(() => {});
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderMentionMultiList(st.gid, st.selected || []));
    return true;
  }

  if (data === 'delete_bot_message') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderDeleteBotGroupPicker());
    return true;
  }
  if (data.startsWith('delmsg_group:')) {
    const gid = Number(data.split(':')[1] || 0);
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderTrackedBotMessagesList(gid));
    return true;
  }
  if (data.startsWith('delmsg:')) {
    const parts = data.split(':');
    const gid = Number(parts[1] || 0);
    const mid = Number(parts[2] || 0);
    if (gid && mid) {
      await api.deleteMessage({ chat_id: gid, message_id: mid }).catch(() => {});
      const list = (await kv.get(`elisha:bot_msgs:${gid}`).catch(() => null)) || [];
      await kv.set(`elisha:bot_msgs:${gid}`, list.filter((x) => Number(x.id) !== mid), { ttl: 86400 * 7 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🗑️ Deleted message #${mid}!` }).catch(() => {});
      await edit(await renderTrackedBotMessagesList(gid));
    }
    return true;
  }

  if (data === 'menu_group_mute') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderGroupAutoDeleteList());
    return true;
  }
  if (data === 'group_mute_select' || data === 'group_unmute_select') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderGroupMuteOrUnmutePicker(data === 'group_unmute_select' ? 'unmute' : 'mute'));
    return true;
  }
  if (data.startsWith('group_mute:') || data.startsWith('group_unmute:')) {
    const gid = Number(data.split(':')[1] || 0);
    const g = await db.select().from(groups).where(eq(groups.id, gid)).get().catch(() => null);
    if (g) {
      const nextMuted = data.startsWith('group_unmute:') ? false : !Boolean(g.muteEnabled);
      await safeRun(db.update(groups).set({ muteEnabled: nextMuted }).where(eq(groups.id, gid)));
      await safeRun(
        db.insert(totalSilenceSettings)
          .values({ chatId: gid, enabled: nextMuted, updatedAt: nowSec() })
          .onConflictDoUpdate({ target: totalSilenceSettings.chatId, set: { enabled: nextMuted, updatedAt: nowSec() } })
      );
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: nextMuted ? '🔇 Group Auto-Delete ON' : '🔊 Group Unmuted' }).catch(() => {});
    }
    await edit(await renderGroupAutoDeleteList());
    return true;
  }

  return false;
}

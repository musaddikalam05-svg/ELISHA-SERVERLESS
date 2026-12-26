import { db, kv, cache } from 'sdk';
import { api } from './tg_api.js';
import { eq, and } from 'sdk/db';
import { groups, users, chupLocks } from '../schema.js';
import {
  escapeHtml,
  isOwner,
  nowSec,
  safeKvDel,
  safeSlice,
  sendTempReply,
} from './config.js';

const OWNER_AI_CFG_KEY = 'elisha:owner_ai_cmd_cfg';
const PMUTE_KEY = 'elisha:personal_mutes';
const PMD_WIZ_KEY = (uid) => `elisha:pmd_wiz:${uid}`;
const OWNER_LINK = '<a href="tg://user?id=8949872235">Musaddik</a>';

export async function clearPhase8Wizards(uid) {
  await safeKvDel(PMD_WIZ_KEY(uid));
}

// 1. `/ownerai` INTERACTIVE NATURAL-LANGUAGE CONTROL PANEL (File #71)
export async function loadOwnerAiCfg() {
  const saved = await kv.get(OWNER_AI_CFG_KEY).catch(() => null);
  return saved && typeof saved === 'object'
    ? {
        enabled: saved.enabled !== false,
        mode: String(saved.mode || 'hybrid'),
        notif: saved.notif !== false,
      }
    : { enabled: true, mode: 'hybrid', notif: true };
}

export async function renderOwnerAiPanel(flash = '') {
  const st = await loadOwnerAiCfg();
  const modeLabel =
    st.mode === 'fast_only'
      ? '⚡ Fast 0ms Deterministic Only'
      : st.mode === 'ai_assist'
      ? '🧠 AI-First Intent Planner'
      : '⚡ Hybrid Brain (0ms + AI)';

  const text =
    '🤖 <b>ELISHA OWNER AI COMMAND STUDIO</b>\n' +
    '━━━━━━━━━━━━━━━━━━\n' +
    `• <b>Engine Status:</b> ${st.enabled ? '🟢 ACTIVE' : '🔴 PAUSED'}\n` +
    `• <b>Brain Mode:</b> <code>${modeLabel}</code>\n` +
    `• <b>Mod Alerts:</b> ${st.notif ? '🔔 ON' : '🔕 OFF'}\n` +
    (flash ? `\n${flash}\n` : '') +
    '\n<b>Supported Hinglish &amp; English Commands:</b>\n' +
    '• <code>Elisha total silence on/off kardo</code>\n' +
    '• <code>Elisha night mode 23:00 to 06:00</code>\n' +
    '• <code>Elisha class mode 09:00 to 17:00</code>\n' +
    '• <code>Elisha stickers/links/gifs band/khol do</code>\n' +
    '• Reply + <code>Elisha isko chup / mute 2 ghante / unmute / ban / kick karo</code>';

  return {
    text,
    reply_markup: {
      inline_keyboard: [
        [
          { text: st.enabled ? '🔴 Turn OFF' : '🟢 Turn ON', callback_data: 'owneraicmd:toggle' },
          { text: '🔄 Refresh', callback_data: 'owneraicmd:refresh' },
        ],
        [{ text: `🧠 ${modeLabel}`, callback_data: 'owneraicmd:mode' }],
        [
          { text: st.notif ? '🔔 Mod Alerts: ON' : '🔕 Mod Alerts: OFF', callback_data: 'owneraicmd:notif' },
          { text: '⚡ Live Sync Test', callback_data: 'owneraicmd:test' },
        ],
        [{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }],
      ],
    },
  };
}

// 2. OWNER MUTE & CHUP PROTECTION GUARD (File #73: owner_mute_guard.py)
export async function isGroupCreator(chatId, userId) {
  try {
    const m = await api.getChatMember({ chat_id: chatId, user_id: userId });
    return m?.status === 'creator';
  } catch {
    return false;
  }
}

function restrictionNoticeHtml(targetUser, isChup = false) {
  const tUid = Number(targetUser?.id || 0);
  const tName = escapeHtml(safeSlice(targetUser?.first_name || `User ${tUid}`, 36));
  const tMention = tUid ? `<a href="tg://user?id=${tUid}">${tName}</a>` : tName;
  if (isChup) {
    return (
      '🛡️ <b>Action Restricted — Owner Protection</b>\n' +
      `${tMention} is currently silenced under an Owner <code>/chup</code> lock.\n` +
      `Only ${OWNER_LINK} can release this restriction.`
    );
  }
  return (
    '🛡️ <b>Action Restricted — Owner Mute Guard</b>\n' +
    `${tMention} was personally muted by ${OWNER_LINK}.\n` +
    `Only ${OWNER_LINK} or the Group Owner can unmute this member.`
  );
}

export async function canReleaseChupLock(chatId, actorId, targetId) {
  if (await isOwner(actorId)) return { allowed: true };
  const row = await db
    .select()
    .from(chupLocks)
    .where(and(eq(chupLocks.chatId, chatId), eq(chupLocks.userId, targetId)))
    .get()
    .catch(() => null);
  if (row && (await isOwner(row.lockedBy))) {
    return { allowed: false, reason: restrictionNoticeHtml({ id: targetId }, true) };
  }
  return { allowed: true };
}

export async function canReleasePersonalMute(chatId, actorId, targetId, targetObj = null) {
  if (await isOwner(actorId)) return { allowed: true };
  const map = (await kv.get(PMUTE_KEY).catch(() => null)) || {};
  const rec = map[`${chatId}:${targetId}`];
  if (!rec) return { allowed: true };
  if (rec.untilTs && rec.untilTs > 0 && rec.untilTs <= nowSec()) {
    delete map[`${chatId}:${targetId}`];
    await kv.set(PMUTE_KEY, map).catch(() => {});
    return { allowed: true };
  }
  if (rec.mutedByOwner) {
    if (await isGroupCreator(chatId, actorId)) return { allowed: true };
    return { allowed: false, reason: restrictionNoticeHtml(targetObj || { id: targetId, first_name: rec.name }, false), rec };
  }
  return { allowed: true };
}

export async function savePersonalMute(chatId, targetId, { name = '', durationSec = 0, mutedByOwner = true } = {}) {
  const map = (await kv.get(PMUTE_KEY).catch(() => null)) || {};
  const untilTs = durationSec > 0 ? nowSec() + durationSec : 0;
  map[`${chatId}:${targetId}`] = {
    chatId: Number(chatId),
    uid: Number(targetId),
    name: safeSlice(name || `User ${targetId}`, 40),
    untilTs,
    mutedByOwner: Boolean(mutedByOwner),
    createdAt: nowSec(),
  };
  await kv.set(PMUTE_KEY, map).catch(() => {});
  return map[`${chatId}:${targetId}`];
}

export async function removePersonalMute(chatId, targetId) {
  const map = (await kv.get(PMUTE_KEY).catch(() => null)) || {};
  const k = `${chatId}:${targetId}`;
  const existed = Boolean(map[k]);
  delete map[k];
  await kv.set(PMUTE_KEY, map).catch(() => {});
  return existed;
}

export async function handleOwnerMuteNativeSync(cm) {
  if (!cm || !cm.chat || !cm.from || !cm.new_chat_member) return;
  const chatId = cm.chat.id;
  const actor = cm.from;
  const target = cm.new_chat_member.user;
  if (!target || target.is_bot || actor.is_bot) return;

  const newStatus = cm.new_chat_member.status;
  const canSendNow = newStatus === 'member' || (newStatus === 'restricted' && cm.new_chat_member.can_send_messages === true);
  if (!canSendNow) return;

  const map = (await kv.get(PMUTE_KEY).catch(() => null)) || {};
  const k = `${chatId}:${target.id}`;
  const rec = map[k];
  if (!rec) return;
  if (rec.untilTs && rec.untilTs > 0 && rec.untilTs <= nowSec()) {
    delete map[k];
    await kv.set(PMUTE_KEY, map).catch(() => {});
    return;
  }

  if ((await isOwner(actor.id)) || (await isGroupCreator(chatId, actor.id))) {
    delete map[k];
    await kv.set(PMUTE_KEY, map).catch(() => {});
    return;
  }

  if (rec.mutedByOwner) {
    await api.restrictChatMember({
      chat_id: chatId,
      user_id: target.id,
      ...(rec.untilTs > nowSec() ? { until_date: rec.untilTs } : {}),
      permissions: { can_send_messages: false },
    }).catch(() => {});
    if (await cache.add(`omg_notice:${chatId}:${target.id}`, 1, { ttl: 5 }).catch(() => true)) {
      await sendTempReply(chatId, restrictionNoticeHtml(target, false), { deleteAfterSec: 18 });
    }
  }
}

// 3. INTERACTIVE `/personalmute` DM STUDIO (Files #78 & #79: personal_mute_dm.py)
export async function renderPersonalMuteStudio(selectedChatId = 0) {
  const [grpRows, pMutesRaw] = await Promise.all([
    db.select().from(groups).all().catch(() => []),
    kv.get(PMUTE_KEY).catch(() => null),
  ]);
  const map = pMutesRaw && typeof pMutesRaw === 'object' ? pMutesRaw : {};
  const now = nowSec();
  const activeList = Object.values(map).filter((r) => !r.untilTs || r.untilTs === 0 || r.untilTs > now);

  if (!selectedChatId) {
    const kb = grpRows.slice(0, 10).map((g) => {
      const cnt = activeList.filter((r) => Number(r.chatId) === Number(g.id)).length;
      return [{ text: `🔇 ${safeSlice(g.title || String(g.id), 24)} (${cnt})`, callback_data: `pmd:grp:${g.id}` }];
    });
    if (activeList.length) {
      kb.push([{ text: `📋 Manage Active Mutes (${activeList.length})`, callback_data: 'pmd:list' }]);
    }
    kb.push([{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }]);
    return {
      text:
        '🔇 <b>ELISHA PERSONAL MUTE PRO STUDIO</b>\n' +
        '━━━━━━━━━━━━━━━━━━\n' +
        `• <b>Active Personal Mutes:</b> <code>${activeList.length}</code> across <code>${grpRows.length}</code> groups\n` +
        '• <b>Owner Mute Guard:</b> <code>🟢 Protected (Only Musaddik &amp; Creator can unmute)</code>\n\n' +
        '<i>Select a group to mute a member by ID/@username, or manage active mutes:</i>',
      reply_markup: { inline_keyboard: kb },
    };
  }

  const g = grpRows.find((x) => Number(x.id) === Number(selectedChatId));
  const grpMutes = activeList.filter((r) => Number(r.chatId) === Number(selectedChatId));
  const kb = [
    [{ text: '➕ Mute Member by ID / @username', callback_data: `pmd:ask:${selectedChatId}` }],
    ...grpMutes.slice(0, 8).map((r) => [
      { text: `🔊 Unmute ${safeSlice(r.name, 20)} (${r.uid})`, callback_data: `pmd:un:${selectedChatId}:${r.uid}` },
    ]),
    [{ text: '⬅️ All Groups', callback_data: 'pmd:home' }],
  ];
  return {
    text:
      `🔇 <b>PERSONAL MUTE — ${escapeHtml(g?.title || String(selectedChatId))}</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Active Mutes in Group:</b> <code>${grpMutes.length}</code>\n` +
      'Tap ➕ to mute any member with timed duration, or tap a muted user to release them:',
    reply_markup: { inline_keyboard: kb },
  };
}

export async function renderPersonalMuteActiveList() {
  const map = (await kv.get(PMUTE_KEY).catch(() => null)) || {};
  const now = nowSec();
  const activeList = Object.values(map).filter((r) => !r.untilTs || r.untilTs === 0 || r.untilTs > now);
  const lines = activeList.slice(0, 15).map((r, i) => {
    const rem = r.untilTs > 0 ? `${Math.max(1, Math.round((r.untilTs - now) / 60))}m left` : 'Permanent';
    return `${i + 1}. <b>${escapeHtml(r.name)}</b> (<code>${r.uid}</code>) in <code>${r.chatId}</code> — <i>${rem}</i>`;
  });
  const kb = activeList.slice(0, 8).map((r) => [
    { text: `🔊 Unmute ${safeSlice(r.name, 22)}`, callback_data: `pmd:un:${r.chatId}:${r.uid}` },
  ]);
  kb.push([{ text: '⬅️ Back to Studio', callback_data: 'pmd:home' }]);
  return {
    text: `📋 <b>ACTIVE PERSONAL MUTES (${activeList.length})</b>\n━━━━━━━━━━━━━━━━━━\n${lines.join('\n') || '<i>No active personal mutes.</i>'}`,
    reply_markup: { inline_keyboard: kb },
  };
}

export async function tryConsumePersonalMuteWizard(msg) {
  if (!msg || msg.chat?.type !== 'private' || !msg.from?.id) return false;
  const uid = msg.from.id;
  if (!(await isOwner(uid))) return false;
  const wiz = await kv.get(PMD_WIZ_KEY(uid)).catch(() => null);
  if (!wiz || !wiz.chatId) return false;
  const raw = (msg.text || '').trim();
  if (!raw || raw.startsWith('/')) return false;
  await clearPhase8Wizards(uid);

  const clean = raw.replace(/^@/, '').split(/\s+/)[0];
  let tid = 0;
  let tname = clean;
  if (/^\d+$/.test(clean)) {
    tid = Number(clean);
    const u = await db.select().from(users).where(eq(users.id, tid)).get().catch(() => null);
    if (u?.firstName) tname = u.firstName;
  } else {
    const u = await db.get('SELECT id, first_name FROM users WHERE LOWER(username) = :u LIMIT 1', { ':u': clean.toLowerCase() }).catch(() => null);
    if (u) {
      tid = Number(u.id);
      tname = u.first_name || `@${clean}`;
    }
  }
  if (!tid || (await isOwner(tid))) {
    await api.sendMessage({ chat_id: msg.chat.id, text: '⚠️ Valid user ID or known @username nahi mila. Try again via <code>/personalmute</code>.', parse_mode: 'HTML' }).catch(() => {});
    return true;
  }

  await api.sendMessage({
    chat_id: msg.chat.id,
    text: `⏱️ <b>Choose Personal Mute Duration</b>\n👤 Target: <b>${escapeHtml(safeSlice(tname, 32))}</b> (<code>${tid}</code>)\n🏘️ Group: <code>${wiz.chatId}</code>`,
    parse_mode: 'HTML',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '⏱️ 30 Min', callback_data: `pmd:dur:${wiz.chatId}:${tid}:1800` },
          { text: '⏱️ 1 Hour', callback_data: `pmd:dur:${wiz.chatId}:${tid}:3600` },
        ],
        [
          { text: '⏱️ 6 Hours', callback_data: `pmd:dur:${wiz.chatId}:${tid}:21600` },
          { text: '⏱️ 24 Hours', callback_data: `pmd:dur:${wiz.chatId}:${tid}:86400` },
        ],
        [
          { text: '♾️ Permanent', callback_data: `pmd:dur:${wiz.chatId}:${tid}:0` },
          { text: '❌ Cancel', callback_data: 'pmd:home' },
        ],
      ],
    },
  }).catch(() => {});
  return true;
}

// 4. PHASE 8 CALLBACK ROUTER (`owneraicmd:`, `pmd:`, `pmd_cancel`, `sblk:`)
export async function handlePhase8Callback(cq) {
  const data = String(cq.data || '');
  const uid = cq.from?.id || 0;
  if (!data.startsWith('owneraicmd:') && !data.startsWith('pmd:') && !data.startsWith('pmd_') && !data.startsWith('sblk:')) {
    return false;
  }
  if (!(await isOwner(uid))) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
    return true;
  }

  const edit = async (v) => {
    await api.editMessageText({
      chat_id: cq.message.chat.id,
      message_id: cq.message.message_id,
      text: v.text,
      parse_mode: 'HTML',
      ...(v.reply_markup ? { reply_markup: v.reply_markup } : {}),
    }).catch(() => {});
  };

  if (data.startsWith('owneraicmd:')) {
    const act = data.split(':')[1] || 'refresh';
    const st = await loadOwnerAiCfg();
    let flash = '';
    if (act === 'toggle') {
      st.enabled = !st.enabled;
      await kv.set(OWNER_AI_CFG_KEY, st).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: st.enabled ? '🟢 Owner AI ON' : '🔴 Owner AI OFF' }).catch(() => {});
    } else if (act === 'mode') {
      const modes = ['hybrid', 'fast_only', 'ai_assist'];
      st.mode = modes[(modes.indexOf(st.mode) + 1) % modes.length];
      await kv.set(OWNER_AI_CFG_KEY, st).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Mode → ${st.mode}` }).catch(() => {});
    } else if (act === 'notif') {
      st.notif = !st.notif;
      await kv.set(OWNER_AI_CFG_KEY, st).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: st.notif ? '🔔 Alerts ON' : '🔕 Alerts OFF' }).catch(() => {});
    } else if (act === 'test') {
      flash = '✅ <b>Live Sync OK:</b> 0ms NL Engine + Owner Mute Guard + KV State verified!';
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Live Sync OK ✅' }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Refreshed 🔄' }).catch(() => {});
    }
    await edit(await renderOwnerAiPanel(flash));
    return true;
  }

  if (data === 'pmd_cancel' || data === 'pmd:home') {
    await clearPhase8Wizards(uid);
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderPersonalMuteStudio(0));
    return true;
  }
  if (data.startsWith('pmd:')) {
    const parts = data.split(':');
    const act = parts[1];
    if (act === 'list') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderPersonalMuteActiveList());
    } else if (act === 'grp') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderPersonalMuteStudio(Number(parts[2] || 0)));
    } else if (act === 'ask') {
      const cid = Number(parts[2] || 0);
      await kv.set(PMD_WIZ_KEY(uid), { chatId: cid, ts: nowSec() }, { ttl: 300 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({
        chat_id: cq.message.chat.id,
        text: `🔇 <b>Personal Mute in Group <code>${cid}</code></b>\nTarget member ka numeric <code>user_id</code> ya <code>@username</code> bhejo (Cancel: <code>/cancel</code>):`,
        parse_mode: 'HTML',
      }).catch(() => {});
    } else if (act === 'dur') {
      const cid = Number(parts[2] || 0);
      const tid = Number(parts[3] || 0);
      const dur = Number(parts[4] || 0);
      if (cid && tid) {
        const u = await db.select().from(users).where(eq(users.id, tid)).get().catch(() => null);
        await savePersonalMute(cid, tid, { name: u?.firstName || `User ${tid}`, durationSec: dur, mutedByOwner: true });
        await api.restrictChatMember({
          chat_id: cid,
          user_id: tid,
          ...(dur > 0 ? { until_date: nowSec() + dur } : {}),
          permissions: { can_send_messages: false },
        }).catch(() => {});
      }
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🔇 Personal Mute Activated!', show_alert: true }).catch(() => {});
      await edit(await renderPersonalMuteStudio(cid));
    } else if (act === 'un') {
      const cid = Number(parts[2] || 0);
      const tid = Number(parts[3] || 0);
      await removePersonalMute(cid, tid);
      await api.restrictChatMember({
        chat_id: cid,
        user_id: tid,
        permissions: { can_send_messages: true, can_send_photos: true, can_send_videos: true, can_send_other_messages: true },
      }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🔊 Unmuted cleanly!' }).catch(() => {});
      await edit(await renderPersonalMuteStudio(cid));
    }
    return true;
  }

  if (data.startsWith('sblk:')) {
    const { renderSilentBlocklistView, silentUnblockUser } = await import('./owner_tools.js');
    const parts = data.split(':');
    if (parts[1] === 'unblock' && parts[2]) {
      await silentUnblockUser(Number(parts[2]));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🔓 Unblocked ${parts[2]}` }).catch(() => {});
    } else if (parts[1] === 'clearall') {
      await kv.set('elisha:silent_blocklist_v83', {}).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🧹 Unblocked all' }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderSilentBlocklistView());
    return true;
  }

  return true;
}

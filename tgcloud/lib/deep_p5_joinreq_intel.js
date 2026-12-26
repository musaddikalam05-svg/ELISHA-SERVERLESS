import { api as telegram, db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq } from 'sdk/db';
import { users } from '../schema.js';
import {
  escapeHtml,
  getIstParts,
  isOwner,
  nowSec,
  PRIMARY_OWNER_ID,
  safeKvDel,
  safeSlice,
} from './config.js';
import { getJoinReqApprovers, removeJoinReqApprover } from './owner_tools.js';

const JR_CFG_KEY = 'elisha:jr_autodm_cfg_v5';
const JR_LOGS_KEY = 'elisha:jr_logs_v5';
const JR_AGG_KEY = 'elisha:jr_agg_v5';
const JR_LINKSTATS_KEY = 'elisha:jr_linkstats_v5';
const JR_CARD_KEY = (tok) => `elisha:jradv_card:${tok}`;
const JR_USER_TOK_KEY = (cid, uid) => `elisha:jradv_utok:${cid}:${uid}`;

export async function getJoinReqAutoDmCfg() {
  const s = await kv.get(JR_CFG_KEY).catch(() => null);
  return s && typeof s === 'object'
    ? {
        enabled: s.enabled !== false,
        send_countdown_poster: Boolean(s.send_countdown_poster),
        send_approved_note: s.send_approved_note !== false,
        notify_owner: s.notify_owner !== false,
      }
    : {
        enabled: true,
        send_countdown_poster: false,
        send_approved_note: true,
        notify_owner: true,
      };
}

export async function isAuthorizedJoinStatsOrApprover(uid) {
  if (!uid) return false;
  if (await isOwner(uid)) return true;
  const approvers = await getJoinReqApprovers();
  return approvers.includes(Number(uid));
}

async function getAllApproverRecipients() {
  const approvers = await getJoinReqApprovers();
  const set = new Set([PRIMARY_OWNER_ID, ...approvers.map(Number)]);
  return [...set].filter((x) => x > 0);
}

function istDateTime(date = new Date()) {
  const { dayKey, prettyIst } = getIstParts(date);
  const [day, time] = prettyIst.split(', ');
  return { date: `${day} ${dayKey.slice(0, 4)}`, footer: `${day} · ${time}`, verified: `${day} ${dayKey.slice(0, 4)}, ${time}` };
}

function formatDossier({ chatId, chatTitle, members, user, fullName, username, bio, visits,
  inv, invUrl, invName, invCreator, requests, joined, dmDelivered, dmMs, reqAgeMs, errDetail }) {
  const count = (n) => Number(n).toLocaleString('en-US');
  const size = Number.isInteger(members) ? ` · <b>${count(members)}</b> members` : '';
  const header = `✦ <b>ELISHA · JOIN DOSSIER</b>\n<b>${escapeHtml(chatTitle || 'Group')}</b>${size}\n<i>Group ID:</i> <code>${chatId}</code>`;
  const tag = username ? ` (@${escapeHtml(username)})` : '';
  const traits = [`ID <code>${user.id}</code>`];
  if (user.is_premium) traits.push('Premium');
  if (user.is_bot) traits.push('Bot');
  const lang = user.language_code?.trim();
  if (lang) traits.push(escapeHtml(safeSlice(lang.toUpperCase(), 8)));
  traits.push(visits > 1 ? `Repeat #${visits}` : 'First Visit');
  const applicant = [
    '<b>APPLICANT</b>',
    `<a href="tg://user?id=${user.id}"><b>${escapeHtml(fullName)}</b></a>${tag}`,
    traits.join(' · '),
  ];
  if (bio) applicant.push(`<i>Bio: ${escapeHtml(safeSlice(bio, 110))}</i>`);

  const source = ['<b>INVITE SOURCE &amp; REACH</b>'];
  if (inv) {
    const label = invName || (inv.is_primary ? 'Primary Invite' : 'Custom Invite');
    source.push(`Label: <b>${escapeHtml(safeSlice(label, 50))}</b>${inv.is_revoked ? ' · <i>Revoked</i>' : ''}`);
    if (invUrl) source.push(`Link: <code>${escapeHtml(invUrl)}</code>`);
    const creator = inv.creator;
    if (creator?.id) {
      const handle = creator.username ? `@${escapeHtml(creator.username.replace(/^@+/, ''))} · ` : '';
      source.push(`Admin: <a href="tg://user?id=${creator.id}"><b>${escapeHtml(invCreator)}</b></a> (${handle}<code>${creator.id}</code>)`);
    } else source.push('Admin: <i>Unknown</i>');
  } else {
    source.push('Label: <b>Direct / Public Group</b>', 'Admin: <i>No Invite Link Used</i>');
  }
  // Bot API has no MTProto invite usage. Show only approvals tracked here.
  const cap = inv?.member_limit > 0 ? ` (cap ${count(inv.member_limit)})` : '';
  const pending = inv?.pending_join_request_count;
  const reach = [`<b>${count(joined)}</b> tracked joined${cap}`,
    Number.isInteger(pending) && pending >= 0 ? `<b>${count(pending)}</b> waiting` : `<b>${count(requests)}</b> requests`];
  if (inv?.expire_date > 0) reach.push(`exp ${istDateTime(new Date(inv.expire_date * 1000)).date}`);
  source.push(`Reach: ${reach.join(' · ')}`);

  const timing = [`<code>${dmMs}ms</code>`];
  if (reqAgeMs != null) timing.push(`recv +${reqAgeMs >= 1000 ? (reqAgeMs / 1000).toFixed(1) + 's' : reqAgeMs + 'ms'}`);
  const status = dmDelivered ? '✅ <b>Auto-DM:</b> Delivered' : '⚠️ <b>Auto-DM:</b> Failed';
  const error = !dmDelivered && errDetail ? `\n<i>Error: ${escapeHtml(safeSlice(errDetail, 115))}</i>` : '';
  return `${header}\n\n<blockquote>${applicant.join('\n')}</blockquote>\n<blockquote>${source.join('\n')}</blockquote>\n\n` +
    `${status} · TG-Serverless (${timing.join(' · ')})${error}\n<i>${istDateTime().footer}</i>`;
}

// 1. LIVE JOIN-REQUEST TELEMETRY + DUAL-BLOCKQUOTE DOSSIER DISPATCHER
export async function recordAndDispatchJoinRequest({
  req,
  chatId,
  chatTitle,
  user,
  dmDelivered,
  dmMs = 0,
  reqAgeMs = null,
  errDetail = '',
}) {
  const cfg = await getJoinReqAutoDmCfg();
  const ts = nowSec();
  const dayKey = getIstParts().dayKey;
  const uid = Number(user?.id || 0);
  // A repeat request must not inherit old decision buttons if the new dossier is muted or undeliverable.
  await safeKvDel(JR_USER_TOK_KEY(chatId, uid));
  const fullName = [user?.first_name, user?.last_name].filter(Boolean).join(' ').trim() || `User ${uid}`;
  const username = String(user?.username || '').trim().replace(/^@+/, '');
  const inv = req?.invite_link || null;
  const invUrl = String(inv?.invite_link || '').trim();
  const invName = String(inv?.name || '').trim();
  const invCreator = inv?.creator ? ([inv.creator.first_name, inv.creator.last_name].filter(Boolean).join(' ').trim() || 'Admin') : '';

  const logs = (await kv.get(JR_LOGS_KEY).catch(() => null)) || [];
  logs.unshift({
    ts,
    dayKey,
    chatId: Number(chatId),
    title: safeSlice(chatTitle || String(chatId), 34),
    uid,
    name: safeSlice(fullName, 32),
    username,
    status: dmDelivered ? 'delivered' : 'blocked',
    dmMs: Number(dmMs || 0),
    err: safeSlice(errDetail || '', 60),
    invUrl: safeSlice(invUrl, 80),
    invName: safeSlice(invName, 32),
  });
  await kv.set(JR_LOGS_KEY, logs.slice(0, 200)).catch(() => {});

  const agg = (await kv.get(JR_AGG_KEY).catch(() => null)) || { total: 0, delivered: 0, posters: 0, approved_notes: 0, chats: [] };
  agg.total = Number(agg.total || 0) + 1;
  if (dmDelivered) agg.delivered = Number(agg.delivered || 0) + 1;
  const chatSet = new Set(Array.isArray(agg.chats) ? agg.chats.map(Number) : []);
  chatSet.add(Number(chatId));
  agg.chats = [...chatSet].slice(0, 100);
  await kv.set(JR_AGG_KEY, agg).catch(() => {});

  let requests, joined;
  if (invUrl) {
    const lmap = (await kv.get(JR_LINKSTATS_KEY).catch(() => null)) || {};
    const k = `${chatId}|${invUrl}`;
    const prev = lmap[k] || { chatId: Number(chatId), chatTitle: safeSlice(chatTitle || String(chatId), 30), url: invUrl, name: invName || 'Invite Link', creator: invCreator || 'Admin', total: 0, delivered: 0, approved: 0, lastTs: 0 };
    prev.total = Number(prev.total || 0) + 1;
    if (dmDelivered) prev.delivered = Number(prev.delivered || 0) + 1;
    prev.lastTs = ts;
    requests = prev.total;
    joined = prev.approved || 0;
    lmap[k] = prev;
    await kv.set(JR_LINKSTATS_KEY, lmap).catch(() => {});
  }

  if (!cfg.notify_owner) return;

  const token = Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
  const [members, visits] = await Promise.all([
    api.getChatMemberCount({ chat_id: chatId }).catch(() => null),
    kv.incr(`elisha:jr_visits:${chatId}:${uid}`, 1).catch(() => logs.filter((r) => r.chatId === chatId && r.uid === uid).length),
  ]);
  if (!invUrl) {
    requests = await kv.incr(`elisha:jr_direct_requests:${chatId}`, 1).catch(() => logs.filter((r) => r.chatId === chatId && !r.invUrl).length);
    joined = await kv.get(`elisha:jr_direct_approved:${chatId}`).catch(() => null) || 0;
  }
  const cardText = formatDossier({
    chatId, chatTitle, members, user, fullName, username, bio: (req.bio || '').trim(), visits,
    inv, invUrl, invName, invCreator, requests, joined, dmDelivered, dmMs, reqAgeMs, errDetail,
  });

  const kb = {
    inline_keyboard: [
      [
        { text: '✅ Accept', callback_data: `jradv:app:${token}` },
        { text: '❌ Reject', callback_data: `jradv:rej:${token}` },
      ],
      [
        { text: '🚫 Ban & Block', callback_data: `jradv:ban:${token}` },
        { text: '📈 Link Report', callback_data: `jradv:stats:${chatId}` },
      ],
    ],
  };

  const recipients = await getAllApproverRecipients();
  const sentMsgs = [];
  for (const rUid of recipients.slice(0, 12)) {
    try {
      const m = await api.sendMessage({
        chat_id: rUid,
        text: cardText,
        parse_mode: 'HTML',
        reply_markup: kb,
        disable_web_page_preview: true,
      });
      if (m?.message_id) sentMsgs.push({ chatId: rUid, messageId: m.message_id });
    } catch {
      // skip
    }
  }

  if (sentMsgs.length) {
    await kv.set(
      JR_CARD_KEY(token),
      {
        token,
        chatId: Number(chatId),
        chatTitle: chatTitle || String(chatId),
        userId: uid,
        fullName: safeSlice(fullName, 36),
        invUrl,
        baseText: cardText,
        sentMsgs,
        decided: false,
        ts,
      },
      { ttl: 86400 * 3 }
    ).catch(() => {});
    await kv.set(JR_USER_TOK_KEY(chatId, uid), token, { ttl: 86400 * 3 }).catch(() => {});
  }
}


export async function markDossierHumanVerified(chatId, user, passed, chatTitle) {
  const userId = user.id;
  const tok = await kv.get(JR_USER_TOK_KEY(chatId, userId)).catch(() => null);
  const current = tok && await kv.get(JR_CARD_KEY(tok)).catch(() => null);
  if (current?.decided || current?.verificationText) return;

  const name = escapeHtml([user.first_name, user.last_name].filter(Boolean).join(' ') || 'Member');
  const member = `<a href="tg://user?id=${userId}">${name}</a>`;
  const username = user.username ? `@${escapeHtml(user.username.replace(/^@+/, ''))}` : '';
  const group = escapeHtml(current?.chatTitle || chatTitle || 'our community');
  const verificationText = passed
    ? '🛡 <b>Human Verification Completed</b>\n━━━━━━━━━━━━━━━━━━\n' +
      `👤 <b>Member:</b> ${member}${username ? ` (${username})` : ''}\n` +
      `🆔 <b>User ID:</b> <code>${userId}</code>\n🏛 <b>Group:</b> <b>${group}</b>\n` +
      `🕒 <b>Verified:</b> <code>${istDateTime().verified}</code>\n\n` +
      '<i>This member started the bot, passed Human Verification, and is waiting for your approval.</i>'
    : '⚠️ <b>ELISHA · HUMAN CHECK NOT PASSED (0/3)</b>\n━━━━━━━━━━━━━━\n' +
      `👤 <b>Applicant:</b> ${member} (${username || '<i>no username</i>'})\n` +
      `🆔 <b>User ID:</b> <code>${userId}</code>\n🏘 <b>Group:</b> <b>${group}</b>\n\n` +
      '<blockquote>All 3 verification attempts failed. Request was <b>NOT</b> auto-declined — please review manually.</blockquote>';

  // Both DMs share the same decision. Never recreate a missing or decided card.
  const card = { ...current, verificationText };
  const ttl = { ttl: 86400 * 3 };
  if (current) {
    const claim = await kv.compareAndSwap(JR_CARD_KEY(tok), current, card, ttl).catch(() => null);
    if (!claim?.ok) return;
  }
  const buttons = passed && current ? { inline_keyboard: [[
    { text: '✅ Approve', callback_data: `jradv:app:${tok}`, style: 'success' },
    { text: '❌ Decline', callback_data: `jradv:rej:${tok}`, style: 'danger' },
  ]] } : undefined;
  const copies = [];
  for (const rid of (await getAllApproverRecipients()).slice(0, 12)) {
    // Preserve the Python divider and line breaks without the automatic quote formatter.
    const params = { chat_id: rid, text: verificationText, parse_mode: 'HTML', disable_web_page_preview: true };
    if (buttons) params.reply_markup = buttons;
    const sent = await telegram.sendMessage(params).catch(async (err) => {
      if (!buttons || err?.code !== 400) return null;
      const plain = buttons.inline_keyboard[0].map(({ text, callback_data }) => ({ text, callback_data }));
      return telegram.sendMessage({ ...params, reply_markup: { inline_keyboard: [plain] } }).catch(() => null);
    });
    if (buttons && sent?.message_id) copies.push({ chatId: rid, messageId: sent.message_id, verification: true });
  }
  if (!copies.length) return;
  const next = { ...card, sentMsgs: [...card.sentMsgs, ...copies] };
  const bound = await kv.compareAndSwap(JR_CARD_KEY(tok), card, next, ttl).catch(() => null);
  if (!bound?.ok) {
    // A reviewer may have decided from the original dossier during delivery.
    for (const sm of copies) {
      await telegram.editMessageReplyMarkup({
        chat_id: sm.chatId, message_id: sm.messageId, reply_markup: { inline_keyboard: [] },
      }).catch(() => {});
    }
  }
}

// 2. JOIN-REQUEST AUTO-DM OWNER CONTROL PANEL (`/joinreqdm`, `jr_dm:*`)
export async function renderJoinReqAutoDmPanel(backCb = 'mpro:home', flash = '') {
  const [cfg, agg, logs] = await Promise.all([
    getJoinReqAutoDmCfg(),
    kv.get(JR_AGG_KEY).catch(() => null),
    kv.get(JR_LOGS_KEY).catch(() => null),
  ]);
  const a = agg && typeof agg === 'object' ? agg : { total: 0, delivered: 0, posters: 0, approved_notes: 0, chats: [] };
  const todayKey = getIstParts().dayKey;
  const todayDel = (Array.isArray(logs) ? logs : []).filter((l) => l.dayKey === todayKey && l.status === 'delivered').length;

  const text =
    '👋 <b>JOIN-REQUEST AUTO-DM PRO (ALL GROUPS &amp; CHANNELS)</b>\n' +
    '━━━━━━━━━━━━━━━━━━\n' +
    '<i>Fires instant Human Verification + Welcome DM whenever anyone requests to join ANY group or channel where ELISHA is admin!</i>\n\n' +
    `• <b>Global Status (All Groups/Channels):</b> ${cfg.enabled ? '🟢 ON' : '🔴 OFF'}\n` +
    `• <b>Attach Today's HD Countdown Poster:</b> ${cfg.send_countdown_poster ? '✅ ON' : '⚪ OFF'}\n` +
    `• <b>Send 'You're In!' Note on Approval:</b> ${cfg.send_approved_note ? '✅ ON' : '⚪ OFF'}\n` +
    `• <b>Owner Instant Request Alerts:</b> ${cfg.notify_owner ? '🔔 ON' : '🔕 OFF'}\n\n` +
    `📊 <b>All-Time Join Requests Handled:</b> <code>${Number(a.total || 0).toLocaleString('en-IN')}</code> (Today: <code>${todayDel}</code>)\n` +
    `✅ <b>Instant DMs Delivered:</b> <code>${Number(a.delivered || 0).toLocaleString('en-IN')}</code>  |  🎉 <b>Approval Notes:</b> <code>${Number(a.approved_notes || 0)}</code>\n` +
    `🏘 <b>Active Chats:</b> <code>${Array.isArray(a.chats) ? a.chats.length : 0}</code>\n` +
    (flash ? `\n${flash}\n` : '') +
    "\n<i>Requirement: Group/Channel invite link must have 'Approve New Members' ON &amp; ELISHA must have 'Invite Users via Link' admin right.</i>";

  return {
    text,
    reply_markup: {
      inline_keyboard: [
        [{ text: cfg.enabled ? '🟢 Auto-DM (All Groups): ON' : '🔴 Auto-DM (All Groups): OFF', callback_data: `jr_dm:tog:enabled:${backCb}` }],
        [
          { text: `🖼️ Countdown Poster: ${cfg.send_countdown_poster ? 'ON' : 'OFF'}`, callback_data: `jr_dm:tog:send_countdown_poster:${backCb}` },
          { text: `🎉 Approval Note: ${cfg.send_approved_note ? 'ON' : 'OFF'}`, callback_data: `jr_dm:tog:send_approved_note:${backCb}` },
        ],
        [
          { text: `🔔 Owner Alerts: ${cfg.notify_owner ? 'ON' : 'OFF'}`, callback_data: `jr_dm:tog:notify_owner:${backCb}` },
          { text: '👁 Preview DM', callback_data: `jr_dm:preview:${backCb}` },
        ],
        [
          { text: '⚡ Race Stats (/autodmstats)', callback_data: 'jrs:24:all' },
          { text: '👥 Approvers', callback_data: 'nmgrd:aplist' },
        ],
        [
          { text: '📈 Link Report (/linkstats)', callback_data: 'jradv:stats:0' },
          { text: '📥 Recent Logs', callback_data: `jr_dm:csv:${backCb}` },
        ],
        [{ text: '⬅️ Back', callback_data: backCb.includes('|') ? backCb.replaceAll('|', ':') : backCb }],
      ],
    },
  };
}

// 3. LIVE 24H / 48H / 7D / ALL-TIME RACE STATS (`/autodmstats`, `jrs:{hrs}:{cid}`)
export async function renderAutoDmRaceStats(windowHours = 24, chatId = null) {
  const logs = (await kv.get(JR_LOGS_KEY).catch(() => null)) || [];
  const now = nowSec();
  const cutoff = windowHours > 0 ? now - windowHours * 3600 : 0;

  const filtered = (Array.isArray(logs) ? logs : []).filter((l) => {
    if (cutoff && Number(l.ts || 0) < cutoff) return false;
    if (chatId !== null && Number(l.chatId) !== Number(chatId)) return false;
    return true;
  });

  const total = filtered.length;
  const del = filtered.filter((l) => l.status === 'delivered').length;
  const blk = total - del;
  const pct = total > 0 ? ((del / total) * 100).toFixed(1) : '0.0';
  const speeds = filtered.map((l) => Number(l.dmMs || 0)).filter((ms) => ms > 0);
  const avgMs = speeds.length ? Math.round(speeds.reduce((a, b) => a + b, 0) / speeds.length) : 0;
  const fastMs = speeds.length ? Math.min(...speeds) : 0;

  const byGrp = new Map();
  for (const l of filtered) {
    const k = String(l.chatId);
    const cur = byGrp.get(k) || { title: l.title || k, total: 0, del: 0, blk: 0 };
    cur.total += 1;
    if (l.status === 'delivered') cur.del += 1;
    else cur.blk += 1;
    byGrp.set(k, cur);
  }
  const topGroups = [...byGrp.values()].sort((a, b) => b.total - a.total).slice(0, 6);

  const wLabel = windowHours === 0 ? 'All-Time (Recent 200)' : windowHours === 168 ? '7d' : `${windowHours}h`;
  const scope = chatId !== null ? `Group <code>${chatId}</code>` : 'Global (All Groups &amp; Channels)';

  const blocks = [
    `⚡ <b>ELISHA · AUTO-DM RACE STATS (${wLabel})</b>\n🏘 <b>Scope:</b> ${scope}`,
    '<blockquote>' +
      `📥 <b>Total Join Requests:</b> <code>${total}</code>\n` +
      `✅ <b>Instant DMs Delivered:</b> <code>${del}</code> (<b>${pct}%</b>)\n` +
      `🚫 <b>Blocked / Unreachable:</b> <code>${blk}</code>` +
      '</blockquote>',
    '<blockquote>' +
      `🏎️ <b>Avg DM Fire Speed:</b> <code>${avgMs ? `${avgMs}ms` : 'N/A'}</code>\n` +
      `⚡ <b>Fastest Delivery:</b> <code>${fastMs ? `${fastMs}ms` : 'N/A'}</code>\n` +
      '📡 <b>Engine Mode:</b> <code>Telegram Serverless Edge</code>' +
      '</blockquote>',
  ];

  if (chatId === null && topGroups.length) {
    const gLines = ['<b>TOP GROUPS</b>'];
    for (const g of topGroups) {
      const gp = g.total ? Math.round((g.del / g.total) * 100) : 0;
      gLines.push(`• <b>${escapeHtml(safeSlice(g.title, 28))}</b> — <code>${g.del}/${g.total}</code> (${gp}%) · Blk <code>${g.blk}</code>`);
    }
    blocks.push(`<blockquote>${gLines.join('\n')}</blockquote>`);
  }
  blocks.push(`<i>Updated ${getIstParts().prettyIst}</i>`);

  const cidTok = chatId !== null ? String(chatId) : 'all';
  const btnRow = [
    [24, '24h'],
    [48, '48h'],
    [168, '7d'],
    [0, 'All'],
  ].map(([hrs, lbl]) => ({
    text: `${hrs === windowHours ? '• ' : ''}${lbl}`,
    callback_data: `jrs:${hrs}:${cidTok}`,
  }));

  return {
    text: blocks.join('\n\n'),
    reply_markup: {
      inline_keyboard: [
        btnRow,
        [
          { text: '🔄 Refresh', callback_data: `jrs:${windowHours}:${cidTok}` },
          { text: '👋 Auto-DM Panel', callback_data: 'jr_dm:open:mpro:home' },
        ],
      ],
    },
  };
}

// 4. SIGNATURE INVITE LINK LEADERBOARD (`/linkstats`, `jradv:stats:{chatId}`)
export async function renderInviteLinkStats(chatId = 0) {
  const lmap = (await kv.get(JR_LINKSTATS_KEY).catch(() => null)) || {};
  const list = Object.values(lmap)
    .filter((r) => !chatId || Number(r.chatId) === Number(chatId))
    .sort((a, b) => Number(b.total || 0) - Number(a.total || 0))
    .slice(0, 12);

  const lines = [
    `📈 <b>INVITE LINK LEADERBOARD${chatId ? ` (Group ${chatId})` : ' (ALL GROUPS)'}</b>`,
    '━━━━━━━━━━━━━━━━━━',
  ];
  if (!list.length) {
    lines.push('<i>No tracked invite-link join requests recorded yet. Requests using named Telegram invite links automatically appear here.</i>');
  } else {
    const medals = ['🥇', '🥈', '🥉'];
    list.forEach((r, i) => {
      const m = medals[i] || `#${i + 1}`;
      lines.push(
        `${m} <b>${escapeHtml(safeSlice(r.name || 'Invite Link', 24))}</b> · <i>${escapeHtml(safeSlice(r.creator || 'Admin', 18))}</i>\n` +
          `   └ 🏘 ${escapeHtml(safeSlice(r.chatTitle || String(r.chatId), 22))} · Reqs: <code>${r.total}</code> · DM: <code>${r.delivered}</code> · Approved: <code>${r.approved || 0}</code>`
      );
    });
  }

  return {
    text: lines.join('\n'),
    reply_markup: {
      inline_keyboard: [
        [
          { text: '🔄 Refresh', callback_data: `jradv:stats:${chatId || 0}` },
          { text: '⚡ Race Stats', callback_data: `jrs:24:${chatId || 'all'}` },
        ],
        [{ text: '🏠 Main Menu', callback_data: 'mpro:home' }],
      ],
    },
  };
}

// 5. GUARD MULTI-APPROVER PANEL (`/autodmapprovers`, `/autodmapprove`, `/autodmremove`, `nmgrd:*`)
export async function renderGuardApproversPanel(flash = '') {
  const approvers = await getJoinReqApprovers();
  const lines = [
    '👥 <b>JOIN-REQUEST AUTHORIZED APPROVERS</b>',
    '━━━━━━━━━━━━━━━━━━━━━━━━',
    `• 👑 <b>Bot Owner:</b> <code>${PRIMARY_OWNER_ID}</code> (Always active)`,
    `• 🛡️ <b>Added Approvers:</b> <code>${approvers.length}</code>`,
    '',
  ];
  const rows = [];
  if (!approvers.length) {
    lines.push('<i>No additional approvers have been added yet.</i>\n');
  } else {
    lines.push('<b>Active Approvers (receive identical Auto-DM &amp; Human Verification Approve/Decline cards with live cross-DM sync):</b>');
    for (let i = 0; i < approvers.slice(0, 15).length; i++) {
      const aid = approvers[i];
      const u = await db.select().from(users).where(eq(users.id, aid)).get().catch(() => null);
      const nm = u?.firstName || `User ${aid}`;
      const un = u?.username ? ` (@${escapeHtml(u.username)})` : '';
      lines.push(`${i + 1}. <a href="tg://user?id=${aid}">${escapeHtml(safeSlice(nm, 24))}</a>${un} — <code>${aid}</code>`);
      rows.push([{ text: `❌ Remove ${safeSlice(nm, 18)} (${aid})`, callback_data: `nmgrd:rmap:${aid}` }]);
    }
    lines.push('');
  }
  lines.push(
    '<b>⚡ Commands (Owner DM):</b>',
    '• Add approver: <code>/autodmapprove USER_ID</code>',
    '• Remove approver: <code>/autodmremove USER_ID</code>',
    '• List approvers: <code>/autodmapprovers</code>'
  );
  if (flash) lines.push(`\n${flash}`);

  if (approvers.length) {
    rows.push([{ text: '🧹 Clear All Approvers', callback_data: 'nmgrd:clrap' }]);
  }
  rows.push([
    { text: '👋 Auto-DM Panel', callback_data: 'jr_dm:open:mpro:home' },
    { text: '⚡ Native Modes', callback_data: 'nmmodes:home' },
  ]);

  return { text: lines.join('\n'), reply_markup: { inline_keyboard: rows } };
}

// 6. DEEP PHASE 5 MASTER CALLBACK ROUTER
export async function handleDeepP5JoinReqCallback(cq) {
  const data = String(cq.data || '');
  const isP5 =
    data.startsWith('jr_dm:') ||
    data.startsWith('jr_verify:') ||
    data.startsWith('jrs:') ||
    data.startsWith('jradv:') ||
    data.startsWith('nmgrd:');
  if (!isP5) return false;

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

  if (data.startsWith('jr_verify:')) {
    await api.answerCallbackQuery({
      callback_query_id: cq.id,
      text: '✅ Verification check received! Solve the quiz buttons sent in your DM.',
      show_alert: true,
    }).catch(() => {});
    return true;
  }

  if (data.startsWith('jrs:')) {
    if (!(await isAuthorizedJoinStatsOrApprover(uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Authorized approvers only!', show_alert: true }).catch(() => {});
      return true;
    }
    const parts = data.split(':');
    const hrs = Number(parts[1] || 24);
    const cidTok = parts[2] || 'all';
    const cid = cidTok === 'all' ? null : Number(cidTok);
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderAutoDmRaceStats(hrs, Number.isFinite(cid) ? cid : null));
    return true;
  }

  if (data.startsWith('jradv:')) {
    if (!(await isAuthorizedJoinStatsOrApprover(uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Authorized approvers only!', show_alert: true }).catch(() => {});
      return true;
    }
    const parts = data.split(':');
    const act = parts[1];
    if (act === 'stats') {
      const cid = Number(parts[2] || 0);
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderInviteLinkStats(cid));
      return true;
    }
    const tok = parts[2] || '';
    if (parts.length !== 3 || !tok || !['app', 'rej', 'ban'].includes(act) || cq.from.is_bot) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Invalid join-request action.', show_alert: true }).catch(() => {});
      return true;
    }
    const card = await kv.get(JR_CARD_KEY(tok)).catch(() => null);
    const msg = cq.message;
    const sentToReviewer = msg?.chat?.type === 'private' && msg.chat.id === uid &&
      card?.sentMsgs?.some((sm) => sm.chatId === uid && sm.messageId === msg.message_id);
    if (!sentToReviewer || card.token !== tok ||
        (await kv.get(JR_USER_TOK_KEY(card.chatId, card.userId)).catch(() => null)) !== tok) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Use your latest join-request DM.', show_alert: true }).catch(() => {});
      return true;
    }
    if (card.decided) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Already decided: ${card.decidedBy || 'Done'}`, show_alert: true }).catch(() => {});
      return true;
    }

    const actorName = safeSlice(cq.from?.first_name || `User ${uid}`, 28);
    // Only one explicit reviewer decision may reach Telegram across all copies of this card.
    const decision = { ...card, decided: true, decidedBy: actorName };
    const claim = await kv.compareAndSwap(JR_CARD_KEY(tok), card, decision, { ttl: 86400 }).catch(() => null);
    if (!claim?.ok) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Could not confirm this decision. Check the latest card.', show_alert: true }).catch(() => {});
      return true;
    }
    let verdictLine = '';
    try {
      if (act === 'app') {
        await api.approveChatJoinRequest({ chat_id: card.chatId, user_id: card.userId });
        verdictLine = `✅ <b>Accepted</b> by <b>${escapeHtml(actorName)}</b> · <code>${getIstParts().prettyIst}</code>`;
        const cfg = await getJoinReqAutoDmCfg();
        if (cfg.send_approved_note) {
          await api.sendMessage({
            chat_id: card.userId,
            text: `🎉 <b>You're In!</b>\nYour request to join <b>${escapeHtml(card.chatTitle)}</b> has been approved. Welcome! ✨`,
            parse_mode: 'HTML',
          }).catch(() => {});
          const agg = (await kv.get(JR_AGG_KEY).catch(() => null)) || {};
          agg.approved_notes = Number(agg.approved_notes || 0) + 1;
          await kv.set(JR_AGG_KEY, agg).catch(() => {});
        }
        if (card.invUrl) {
          const lmap = (await kv.get(JR_LINKSTATS_KEY).catch(() => null)) || {};
          const k = `${card.chatId}|${card.invUrl}`;
          if (lmap[k]) {
            lmap[k].approved = Number(lmap[k].approved || 0) + 1;
            await kv.set(JR_LINKSTATS_KEY, lmap).catch(() => {});
          }
        } else {
          await kv.incr(`elisha:jr_direct_approved:${card.chatId}`, 1).catch(() => {});
        }
      } else if (act === 'rej') {
        await api.declineChatJoinRequest({ chat_id: card.chatId, user_id: card.userId });
        verdictLine = `❌ <b>Rejected</b> by <b>${escapeHtml(actorName)}</b> · <code>${getIstParts().prettyIst}</code>`;
        await api.sendMessage({
          chat_id: card.userId,
          text: `❌ Your request to join <b>${escapeHtml(card.chatTitle)}</b> was declined.`,
          parse_mode: 'HTML',
        }).catch(() => {});
      } else if (act === 'ban') {
        await api.declineChatJoinRequest({ chat_id: card.chatId, user_id: card.userId }).catch(() => {});
        await api.banChatMember({ chat_id: card.chatId, user_id: card.userId }).catch(() => {});
        verdictLine = `🚫 <b>Banned &amp; Blocked</b> by <b>${escapeHtml(actorName)}</b> · <code>${getIstParts().prettyIst}</code>`;
      }
    } catch (e) {
      if (!verdictLine) {
        await kv.compareAndSwap(JR_CARD_KEY(tok), decision, card, { ttl: 86400 * 3 }).catch(() => {});
      }
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `⚠️ ${safeSlice(e?.message || 'Telegram error', 120)}`, show_alert: true }).catch(() => {});
      return true;
    }

    await api.answerCallbackQuery({ callback_query_id: cq.id, text: act === 'app' ? '✅ Approved & synced!' : act === 'ban' ? '🚫 Banned & synced!' : '❌ Rejected & synced!' }).catch(() => {});

    const decidedKb = { inline_keyboard: [[{ text: '📈 Link Report', callback_data: `jradv:stats:${card.chatId}` }]] };
    for (const sm of card.sentMsgs || []) {
      const client = sm.verification ? telegram : api;
      await client.editMessageText({
        chat_id: sm.chatId,
        message_id: sm.messageId,
        text: `${sm.verification ? card.verificationText : card.baseText}\n\n${verdictLine}`,
        parse_mode: 'HTML',
        reply_markup: sm.verification ? { inline_keyboard: [] } : decidedKb,
        disable_web_page_preview: true,
      }).catch(() => {});
    }
    return true;
  }

  if (data.startsWith('nmgrd:')) {
    const parts = data.split(':');
    const act = parts[1];
    if (act === 'app' || act === 'rej') {
      if (!(await isAuthorizedJoinStatsOrApprover(uid))) {
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Authorized approvers only!', show_alert: true }).catch(() => {});
        return true;
      }
      // Legacy approval buttons contain only IDs and cannot identify the current request.
      if (act === 'app') {
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Use Accept on your latest join-request DM.', show_alert: true }).catch(() => {});
        return true;
      }
      const cid = Number(parts[2] || 0);
      const tid = Number(parts[3] || 0);
      if (cid && tid) {
        await api.declineChatJoinRequest({ chat_id: cid, user_id: tid }).catch(() => {});
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: '❌ Declined!' }).catch(() => {});
        await edit({ text: `❌ Declined user <code>${tid}</code> for group <code>${cid}</code>.` });
      }
      return true;
    }

    if (!owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
      return true;
    }
    if (act === 'rmap' && parts[2]) {
      await removeJoinReqApprover(Number(parts[2]));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `❌ Removed ${parts[2]}` }).catch(() => {});
    } else if (act === 'clrap') {
      await kv.set('elisha:joinreq_approvers', []).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🧹 Cleared all added approvers' }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderGuardApproversPanel());
    return true;
  }

  if (data.startsWith('jr_dm:')) {
    if (!owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
      return true;
    }
    const parts = data.split(':');
    const act = parts[1];
    if (act === 'tog' && parts[2]) {
      const key = parts[2];
      const backCb = parts.slice(3).join(':') || 'mpro:home';
      const cfg = await getJoinReqAutoDmCfg();
      if (Object.prototype.hasOwnProperty.call(cfg, key)) {
        cfg[key] = !Boolean(cfg[key]);
        await kv.set(JR_CFG_KEY, cfg).catch(() => {});
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: `${key} → ${cfg[key] ? 'ON' : 'OFF'}` }).catch(() => {});
      }
      await edit(await renderJoinReqAutoDmPanel(backCb));
      return true;
    }
    const backCb = parts.slice(2).join(':') || 'mpro:home';
    if (act === 'preview') {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Sending Auto-DM preview 👀' }).catch(() => {});
      await api.sendMessage({
        chat_id: cq.message.chat.id,
        text:
          '🛡️ <b>QUICK HUMAN VERIFICATION (PREVIEW)</b>\n' +
          '━━━━━━━━━━━━━━━━━━\n' +
          'Welcome <b>Scholar</b>!\n' +
          'Group join karne ke liye bas yeh quick check solve karo — solve karte hi admins ko live notification chala jayega! ✨',
        parse_mode: 'HTML',
        reply_markup: { inline_keyboard: [[{ text: '🛡 Complete Human Verification', callback_data: 'jr_verify:0' }]] },
      }).catch(() => {});
      return true;
    }
    if (act === 'csv') {
      const logs = (await kv.get(JR_LOGS_KEY).catch(() => null)) || [];
      const recent = (Array.isArray(logs) ? logs : []).slice(0, 15).map(
        (l, i) => `${i + 1}. ${l.status === 'delivered' ? '✅' : '🚫'} <b>${escapeHtml(l.name)}</b> (<code>${l.uid}</code>) → ${escapeHtml(l.title)} (${l.dmMs || 0}ms)`
      );
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit({
        text: `📥 <b>RECENT JOIN-REQUEST LOGS (${recent.length})</b>\n━━━━━━━━━━━━━━━━━━\n${recent.join('\n') || '<i>No logs yet.</i>'}`,
        reply_markup: { inline_keyboard: [[{ text: '⬅️ Back to Auto-DM Panel', callback_data: `jr_dm:open:${backCb}` }]] },
      });
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderJoinReqAutoDmPanel(backCb));
    return true;
  }

  return false;
}

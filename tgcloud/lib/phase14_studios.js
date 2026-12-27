import { db, kv, cache } from 'sdk';
import { api } from './tg_api.js';
import { eq } from 'sdk/db';
import { groups, wordTriggers } from '../schema.js';
import {
  escapeHtml,
  getGroupSetting,
  getIstParts,
  isChatAdmin,
  isOwner,
  nowSec,
  parseBoolSetting,
  safeKvDel,
  safeRun,
  safeSlice,
  sendTempReply,
  setGroupSetting,
} from './config.js';
import { getRealReplyUser } from './approve_perms.js';
import { YAKEEN_TESTS, getUpcomingTestIndex, renderYakeenTestView } from './yakeen_planner.js';

const SEED_YPT = {"8949872235": {"id": 8949872235, "username": "", "full_name": "𓆩𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴𓆪", "registered_at": "2026-10-16T09:45:06.591444+00:00"}, "7333875513": {"id": 7333875513, "username": "Sunflower9389", "full_name": "kareena", "registered_at": "2026-10-16T09:50:01.960061+00:00"}, "8898755864": {"id": 8898755864, "username": "", "full_name": "Shaidai", "registered_at": "2026-10-16T09:52:55.474293+00:00"}, "8812085402": {"id": 8812085402, "username": "", "full_name": "✘", "registered_at": "2026-10-16T09:54:36.765456+00:00"}, "8839042626": {"id": 8839042626, "username": "chintuchaala", "full_name": "billu badmosh", "registered_at": "2026-10-18T03:31:39.778535+00:00"}, "7177712989": {"id": 7177712989, "username": "", "full_name": "Yashaswi", "registered_at": "2026-10-19T09:50:54.290654+00:00"}, "6902802509": {"id": 6902802509, "username": "Rajbhardwaj021", "full_name": "RB", "registered_at": "2026-10-21T16:23:31.766275+00:00"}, "8476048467": {"id": 8476048467, "username": "", "full_name": "Ayan Naskar", "registered_at": "2026-10-22T06:53:06.084584+00:00"}, "8309557216": {"id": 8309557216, "username": "", "full_name": "Jangid", "registered_at": "2026-10-24T04:55:08.781957+00:00"}, "7151106212": {"id": 7151106212, "username": "", "full_name": "Minal Patil", "registered_at": "2026-10-28T05:28:39.590101+00:00"}, "7450100868": {"id": 7450100868, "username": "", "full_name": "I am Patel", "registered_at": "2026-11-01T02:43:53.758384+00:00"}, "7963387334": {"id": 7963387334, "username": "", "full_name": "** Kajal Chaudhary **", "registered_at": "2026-11-02T02:44:53.718992+00:00"}, "8568505024": {"id": 8568505024, "username": "RAJARSHI_NASKAR", "full_name": "Rajarshi Naskar", "registered_at": "2026-11-03T03:36:35.520361+00:00"}, "8895085909": {"id": 8895085909, "username": "gyrusSULCUS_helixstructure", "full_name": "AMAN Rathore", "registered_at": "2026-11-04T03:37:00.141442+00:00"}, "8936796608": {"id": 8936796608, "username": "brumby_moon", "full_name": "Dr.meow", "registered_at": "2026-11-04T11:11:14.759079+00:00"}, "7137025424": {"id": 7137025424, "username": "", "full_name": "𝓟𝓲𝓷𝓴𝔂", "registered_at": "2026-11-04T11:43:24.107956+00:00"}, "7837391641": {"id": 7837391641, "username": "", "full_name": "ꪖꪗꪖꪀꪮᛕꪮ꠹꠸", "registered_at": "2026-11-09T10:15:54.552219+00:00"}};
const WDG_KEY = (wid) => `elisha:wdg_wh:${wid}`;
const WDG_BLOCK_KEY = (uid) => `elisha:wdg_blk:${uid}`;
const YKPRO_CFG_KEY = 'elisha:ykpro_announce_v1';
const YPT_KV_KEY = 'elisha:ypt_registry_v1';

const GROUP_LINK_ASK_RE =
  /(?:\b(?:is|this|iss)\s+(?:group|grp|gc)\s+(?:ka\s+)?(?:invite\s+)?link\b|\b(?:group|grp|gc)\s+(?:invite\s+)?link\s+(?:hai\s+kya|do|bhejo|send|dedo|chahiye|pls|please|share)\b|\binvite\s+link\s+(?:do|bhejo|send|pls|please)\b)/i;

// ==============================================================================
// 1. DEDUPED WELCOME HELPER (File #131: welcome.py)
// ==============================================================================
export async function shouldSendDedupedWelcome(chatId, memberId) {
  return await cache.add(`wel_dedupe:${chatId}:${memberId}`, 1, { ttl: 10 }).catch(() => true);
}

// ==============================================================================
// 2. PROTECTED DM WHISPER SYSTEM (`/wh`, `/burn`, `/twh`, `/start wh_<id>`, `wdg:`) (File #132)
// ==============================================================================
export async function handleWhisperDmGroupCommand(cmd, arg, msg) {
  const chatId = msg.chat.id;
  const threadId = msg.message_thread_id || 0;
  const sender = msg.from;
  if (!sender?.id) return true;

  if (cmd === 'wh_help') {
    await api.sendMessage({
      chat_id: chatId,
      text:
        '🤫 <b>ELISHA PROTECTED WHISPER SYSTEM</b>\n' +
        '━━━━━━━━━━━━━━━━━━\n' +
        '• <code>/wh @user Secret msg</code> (or reply with <code>/wh Secret msg</code>)\n' +
        '• <code>/burn @user Secret msg</code> — Burn-after-read (wipes immediately after 1st view)\n' +
        '• <code>/twh @user Secret msg</code> — 10-minute self-destructing secret\n' +
        '• <code>/wh_unblock</code> — Clear your whisper blocklist',
      parse_mode: 'HTML',
      ...(threadId ? { message_thread_id: threadId } : {}),
    });
    return true;
  }

  if (cmd === 'wh_cancel') {
    await sendTempReply(chatId, '✅ Cancelled whisper state.', { threadId, deleteAfterSec: 8 });
    return true;
  }

  if (cmd === 'wh_unblock') {
    await safeKvDel(WDG_BLOCK_KEY(sender.id));
    await sendTempReply(chatId, '🔓 Cleared your personal whisper blocklist.', { threadId, deleteAfterSec: 10 });
    return true;
  }

  // Delete original command in groups so the secret stays hidden!
  if (msg.chat.type !== 'private') {
    await api.deleteMessage({ chat_id: chatId, message_id: msg.message_id }).catch(() => {});
  }

  const repUser = getRealReplyUser(msg);
  let targetId = repUser?.id || 0;
  let targetUname = repUser?.username ? `@${repUser.username}` : '';
  let targetLabel = repUser?.first_name || '';
  let secretText = String(arg || '').trim();

  if (!repUser) {
    const sp = secretText.indexOf(' ');
    if (sp > 0) {
      const tok = secretText.slice(0, sp).trim();
      secretText = secretText.slice(sp + 1).trim();
      if (/^\d+$/.test(tok)) {
        targetId = Number(tok);
        targetLabel = `User ${targetId}`;
      } else if (tok.startsWith('@')) {
        targetUname = tok;
        targetLabel = tok;
      }
    }
  }

  if ((!targetId && !targetUname) || !secretText) {
    await sendTempReply(chatId, `🤫 Usage: Reply with <code>/${cmd} secret message</code> or <code>/${cmd} @username secret message</code>`, { threadId, deleteAfterSec: 12 });
    return true;
  }

  const wid = Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
  const isAnon = ['anon', 'awh', 'aburn', 'anonburn'].includes(cmd);
  const isBurn = ['burn', 'bwh', 'wburn', 'aburn', 'anonburn'].includes(cmd);
  const mode = isBurn ? 'burn' : cmd === 'twh' ? 'timed' : isAnon ? 'anon' : 'normal';
  const ttlSec = mode === 'timed' ? 600 : 86400 * 3;
  const rec = {
    wid,
    mode,
    senderId: sender.id,
    senderName: isAnon ? 'someone 👀' : safeSlice(sender.first_name || 'Someone', 32),
    targetId,
    targetUname: targetUname.toLowerCase(),
    targetLabel: safeSlice(targetLabel || targetUname || 'Recipient', 32),
    text: safeSlice(secretText, 1000),
    createdAt: nowSec(),
    expiresAt: mode === 'timed' ? nowSec() + 600 : 0,
  };
  await kv.set(WDG_KEY(wid), rec, { ttl: ttlSec }).catch(() => {});

  const modeTag = mode === 'burn' ? '🔥 Burn-After-Read Whisper' : mode === 'timed' ? '⏱️ 10-Min Timed Whisper' : '🤫 Protected Whisper';
  const mentionHtml = targetId
    ? `<a href="tg://user?id=${targetId}">${escapeHtml(rec.targetLabel)}</a>`
    : escapeHtml(rec.targetLabel);

  await api.sendMessage({
    chat_id: chatId,
    text: `${modeTag} for ${mentionHtml}\n<i>Only the recipient can unlock this secret:</i>`,
    parse_mode: 'HTML',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '🔓 View Secret', callback_data: `wdg:open:${wid}` },
          { text: '📩 Open in DM', url: `https://t.me/Elisha_m_bot?start=wh_${wid}` },
        ],
      ],
    },
    ...(threadId ? { message_thread_id: threadId } : {}),
  }).catch(() => {});
  return true;
}

export async function openWhisperInDm(msg, wid) {
  const uid = msg.from?.id || 0;
  const uname = msg.from?.username ? `@${msg.from.username.toLowerCase()}` : '';
  const rec = await kv.get(WDG_KEY(wid)).catch(() => null);
  if (!rec) {
    await api.sendMessage({ chat_id: msg.chat.id, text: '🔒 This whisper has expired or already burned!' }).catch(() => {});
    return;
  }
  const allowed =
    (await isOwner(uid)) ||
    uid === rec.senderId ||
    (rec.targetId && uid === rec.targetId) ||
    (rec.targetUname && uname === rec.targetUname);
  if (!allowed) {
    await api.sendMessage({ chat_id: msg.chat.id, text: '⛔ This whisper is NOT for you!' }).catch(() => {});
    return;
  }
  if (rec.mode === 'burn' && uid !== rec.senderId) {
    await safeKvDel(WDG_KEY(wid));
  }
  await api.sendMessage({
    chat_id: msg.chat.id,
    text:
      `🤫 <b>PROTECTED WHISPER</b>${rec.mode === 'burn' ? ' (🔥 Burned now!)' : ''}\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `👤 <b>From:</b> ${escapeHtml(rec.senderName)}\n` +
      `💬 ${escapeHtml(rec.text)}`,
    parse_mode: 'HTML',
    reply_markup: {
      inline_keyboard: [[{ text: '🚫 Block Sender Whispers', callback_data: `wdg:block:${wid}:${rec.senderId}` }]],
    },
  }).catch(() => {});
}

// ==============================================================================
// 3. WORD STICKER TRIGGERS STUDIO + SMART SAME-GROUP LINK AUTO-REPLY (File #133)
// ==============================================================================
export async function renderWordStickerStudio(chatId, title = 'Group') {
  const [rows, autoLink, cd] = await Promise.all([
    db.select().from(wordTriggers).where(eq(wordTriggers.chatId, chatId)).all().catch(() => []),
    getGroupSetting(chatId, 'auto_group_link_enabled', '1'),
    getGroupSetting(chatId, 'word_trigger_cooldown', '15'),
  ]);
  const linkOn = parseBoolSetting(autoLink, true);
  const lines = rows.slice(0, 12).map((r, i) => `${i + 1}. <code>${escapeHtml(r.triggerWord)}</code> → <i>${escapeHtml(r.replyType)}</i>`);
  return {
    text:
      `🎭 <b>WORD → STICKER / TEXT / LINK STUDIO — ${escapeHtml(safeSlice(title, 26))}</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Saved Triggers:</b> <code>${rows.length}</code>  ·  <b>Cooldown:</b> <code>${escapeHtml(cd)}s</code>\n` +
      `• <b>Smart Same-Group Link Auto-Reply:</b> ${linkOn ? '🟢 ON' : '⚪ OFF'}\n\n` +
      (lines.length ? lines.join('\n') : '<i>No word triggers added yet.</i>') +
      '\n\n<b>Add Commands:</b> <code>/addwordsticker word</code> (reply sticker) · <code>/addwordtext word | reply</code> · <code>/addwordlink word | link</code>',
    reply_markup: {
      inline_keyboard: [
        [
          { text: `🔗 Auto Group Link: ${linkOn ? 'ON' : 'OFF'}`, callback_data: `wst:${chatId}:autolink` },
          { text: `⏱️ Cooldown: ${cd}s`, callback_data: `wst:${chatId}:cd` },
        ],
        [
          { text: '🗑 Clear All Triggers', callback_data: `wst:${chatId}:clrall` },
        ],
      ],
    },
  };
}

// Smart Same-Group Invite Link Auto-Reply (STRICTLY THIS chat.id ONLY, verifies admin invite right!)
export async function tryAutoReplySameGroupLink(msg) {
  if (!msg || !msg.chat || msg.chat.type === 'private' || msg.from?.is_bot) return false;
  const raw = (msg.text || '').trim();
  if (!raw || raw.startsWith('/') || raw.length > 140) return false;
  if (!GROUP_LINK_ASK_RE.test(raw)) return false;

  const chatId = msg.chat.id;
  const enabled = parseBoolSetting(await getGroupSetting(chatId, 'auto_group_link_enabled', '1'), true);
  if (!enabled) return false;
  if (!(await cache.add(`autolink_cd:${chatId}`, 1, { ttl: 30 }).catch(() => false))) return false;

  try {
    const link = await api.exportChatInviteLink({ chat_id: chatId });
    if (!link) return false;
    await api.sendMessage({
      chat_id: chatId,
      text: `🔗 <b>${escapeHtml(msg.chat.title || 'Group')} Invite Link:</b>\n${escapeHtml(link)}`,
      parse_mode: 'HTML',
      reply_to_message_id: msg.message_id,
      ...(msg.message_thread_id ? { message_thread_id: msg.message_thread_id } : {}),
    }).catch(() => {});
    return true;
  } catch {
    return false;
  }
}

// ==============================================================================
// 4. YAKEEN ANNOUNCER PRO STUDIO & SUBJECT DETAIL CARDS (Files #134–137)
// ==============================================================================
export async function loadYakeenAnnounceCfg() {
  const saved = await kv.get(YKPRO_CFG_KEY).catch(() => null);
  return saved && typeof saved === 'object'
    ? { enabled: Boolean(saved.enabled), postTime: String(saved.postTime || '08:00'), batch: String(saved.batch || 'yakeen2'), lastSentDate: String(saved.lastSentDate || '') }
    : { enabled: false, postTime: '08:00', batch: 'yakeen2', lastSentDate: '' };
}

export async function renderYakeenAnnouncerProStudio() {
  const cfg = await loadYakeenAnnounceCfg();
  const upIdx = getUpcomingTestIndex();
  const t = YAKEEN_TESTS[upIdx] || YAKEEN_TESTS[0];
  return {
    text:
      '📢 <b>YAKEEN ANNOUNCER PRO CONTROL CENTER</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Daily Auto-Announce:</b> ${cfg.enabled ? '🟢 ON' : '⚪ OFF'} at <code>${escapeHtml(cfg.postTime)} IST</code>\n` +
      `• <b>Active Batch:</b> <code>${escapeHtml(cfg.batch.toUpperCase())}</code>\n` +
      `• <b>Next Upcoming Test:</b> <b>${escapeHtml(t?.name || 'Test')}</b> (<code>${escapeHtml(t?.date || '')}</code>)\n\n` +
      '<i>Inspect subject cards or broadcast upcoming test syllabus to all approved groups:</i>',
    reply_markup: {
      inline_keyboard: [
        [
          { text: `⏰ Auto-Post: ${cfg.enabled ? 'ON' : 'OFF'}`, callback_data: 'ykpro:tog' },
          { text: `🕘 Time: ${cfg.postTime} IST`, callback_data: 'ykpro:time' },
        ],
        [
          { text: '🚀 Announce to All Groups', callback_data: 'ykpro:sendnow' },
          { text: '📋 View Full Planner', callback_data: `yk:t:${upIdx}` },
        ],
        [
          { text: '⚛️ Physics', callback_data: `ykcard:${upIdx}:physics` },
          { text: '🧪 Chemistry', callback_data: `ykcard:${upIdx}:chemistry` },
          { text: '🌿 Botany', callback_data: `ykcard:${upIdx}:botany` },
          { text: '🧬 Zoology', callback_data: `ykcard:${upIdx}:zoology` },
        ],
        [{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }],
      ],
    },
  };
}

export function renderYakeenSubjectDetailCard(testIdx, subjectKey) {
  const idx = Math.max(0, Math.min(YAKEEN_TESTS.length - 1, Number(testIdx || 0)));
  const t = YAKEEN_TESTS[idx];
  const meta = {
    physics: ['⚛️', 'Physics'],
    chemistry: ['🧪', 'Chemistry'],
    botany: ['🌿', 'Botany'],
    zoology: ['🧬', 'Zoology'],
  }[subjectKey] || ['📘', 'Physics'];
  const chaps = Array.isArray(t?.[subjectKey]) ? t[subjectKey] : [];
  const lines = chaps.map((c, i) => `${i + 1}. ${escapeHtml(c)}`).join('\n') || '<i>Full syllabus / revision</i>';
  return {
    text:
      `${meta[0]} <b>${meta[1].toUpperCase()} SYLLABUS — ${escapeHtml(t?.name || '')}</b>\n` +
      `📅 <code>${escapeHtml(t?.date || '')}</code>  ·  <i>${escapeHtml(t?.type || '')}</i>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      lines,
    reply_markup: {
      inline_keyboard: [
        [
          { text: '⚛️ Phy', callback_data: `ykcard:${idx}:physics` },
          { text: '🧪 Chem', callback_data: `ykcard:${idx}:chemistry` },
          { text: '🌿 Bot', callback_data: `ykcard:${idx}:botany` },
          { text: '🧬 Zoo', callback_data: `ykcard:${idx}:zoology` },
        ],
        [{ text: '⬅️ Back to Test Overview', callback_data: `yk:t:${idx}` }],
      ],
    },
  };
}

export async function broadcastUpcomingYakeenTest() {
  const upIdx = getUpcomingTestIndex();
  const view = renderYakeenTestView(upIdx);
  const grpRows = await db.select().from(groups).all().catch(() => []);
  let sent = 0;
  for (const g of grpRows.slice(0, 20)) {
    if (g.isApproved === false) continue;
    try {
      await api.sendMessage({ chat_id: g.id, text: view.text, parse_mode: 'HTML', reply_markup: view.reply_markup });
      sent += 1;
    } catch {
      // skip
    }
  }
  return sent;
}

export async function tickYakeenAnnouncement() {
  const cfg = await loadYakeenAnnounceCfg();
  if (!cfg.enabled) return;
  const ist = getIstParts();
  const hhmm = `${String(ist.hour).padStart(2, '0')}:${String(ist.minute).padStart(2, '0')}`;
  if (hhmm !== cfg.postTime || cfg.lastSentDate === ist.dayKey) return;
  cfg.lastSentDate = ist.dayKey;
  await kv.set(YKPRO_CFG_KEY, cfg).catch(() => {});
  await broadcastUpcomingYakeenTest();
}

// ==============================================================================
// 5. YPT REGISTRATIONS REGISTRY (`/ypt` & Owner-only `/yptlist`) (File #138)
// ==============================================================================
export async function loadYptRegistry() {
  const saved = await kv.get(YPT_KV_KEY);
  const reg = saved && typeof saved === 'object' ? saved : JSON.parse(JSON.stringify(SEED_YPT));
  for (const row of await db.all('SELECT * FROM ypt_registrations')) reg[String(row.id)] = row;
  return reg;
}

export async function registerYptUser(user) {
  if (!user?.id) return null;
  try {
    const reg = await loadYptRegistry();
    if (Object.hasOwn(reg, String(user.id))) return false;
    const result = await db.run(`INSERT INTO ypt_registrations(id,username,first_name,last_name,full_name,registered_at)
      VALUES (:id,:username,:first,:last,:full,:at) ON CONFLICT(id) DO NOTHING RETURNING id`,
    { ':id': user.id, ':username': user.username ?? null, ':first': user.first_name ?? null, ':last': user.last_name ?? null,
      ':full': [user.first_name,user.last_name].filter(Boolean).join(' '), ':at': new Date().toISOString().replace('Z', '+00:00') });
    return result.rows.length > 0;
  } catch (error) { console.error('YPT_REGISTRY_WRITE_ERROR:', String(error?.message || error)); return null; }
}

export async function renderYptListText() {
  const reg = await loadYptRegistry();
  const list = Object.values(reg);
  const lines = list.slice(0, 40).map((r, i) => {
    const un = r.username ? ` (@${escapeHtml(r.username)})` : '';
    return `${i + 1}. <b>${escapeHtml(safeSlice(r.full_name || String(r.id), 30))}</b>${un} — <code>${r.id}</code>`;
  });
  return (
    `📋 <b>ELISHA YPT STUDY GROUP REGISTRY (${list.length} Scholars)</b>\n` +
    '━━━━━━━━━━━━━━━━━━\n' +
    (lines.length ? lines.join('\n') : '<i>No YPT registrations yet.</i>') +
    '\n\n<i>Students can join via <code>/ypt</code>.</i>'
  );
}

// ==============================================================================
// 6. PHASE 14 CALLBACK ROUTER (`wdg:`, `wst:`, `ykpro:`, `ykcard:`)
// ==============================================================================
export async function handlePhase14Callback(cq) {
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

  // Protected Whisper (`wdg:open|block:{wid}`)
  if (data.startsWith('wdg:')) {
    const parts = data.split(':');
    const act = parts[1];
    const wid = parts[2] || '';
    if (act === 'open') {
      const rec = await kv.get(WDG_KEY(wid)).catch(() => null);
      if (!rec) {
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🔒 Whisper expired or already burned!', show_alert: true }).catch(() => {});
        return true;
      }
      const uname = cq.from?.username ? `@${cq.from.username.toLowerCase()}` : '';
      const allowed =
        owner || uid === rec.senderId || (rec.targetId && uid === rec.targetId) || (rec.targetUname && uname === rec.targetUname);
      if (!allowed) {
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: '⛔ This whisper is NOT for you!', show_alert: true }).catch(() => {});
        return true;
      }
      if (rec.mode === 'burn' && uid !== rec.senderId) await safeKvDel(WDG_KEY(wid));
      await api.answerCallbackQuery({
        callback_query_id: cq.id,
        text: `${rec.mode === 'burn' ? '🔥 [BURNED] ' : '🤫 '}From ${rec.senderName}: ${safeSlice(rec.text, 160)}`,
        show_alert: true,
      }).catch(() => {});
      return true;
    }
    if (act === 'block' && parts[3]) {
      const blk = (await kv.get(WDG_BLOCK_KEY(uid)).catch(() => null)) || [];
      if (!blk.includes(Number(parts[3]))) blk.push(Number(parts[3]));
      await kv.set(WDG_BLOCK_KEY(uid), blk).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🚫 Blocked sender whispers!', show_alert: true }).catch(() => {});
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    return true;
  }

  // Word Sticker Studio (`wst:{chatId}:autolink|cd|clrall`)
  if (data.startsWith('wst:')) {
    const [, cidStr, act] = data.split(':');
    const cid = Number(cidStr || 0);
    if (!cid || !(await isChatAdmin(cid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Admin only!', show_alert: true }).catch(() => {});
      return true;
    }
    if (act === 'autolink') {
      const cur = parseBoolSetting(await getGroupSetting(cid, 'auto_group_link_enabled', '1'), true);
      await setGroupSetting(cid, 'auto_group_link_enabled', cur ? '0' : '1');
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Auto Group Link → ${cur ? 'OFF' : 'ON'}` }).catch(() => {});
    } else if (act === 'cd') {
      const opts = [5, 10, 15, 30, 60];
      const cur = Number((await getGroupSetting(cid, 'word_trigger_cooldown', '15')) || 15);
      const nxt = opts[(opts.indexOf(cur) + 1) % opts.length];
      await setGroupSetting(cid, 'word_trigger_cooldown', String(nxt));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Cooldown → ${nxt}s` }).catch(() => {});
    } else if (act === 'clrall') {
      await safeRun(db.delete(wordTriggers).where(eq(wordTriggers.chatId, cid)));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Cleared all word triggers 🗑' }).catch(() => {});
    }
    await edit(await renderWordStickerStudio(cid, cq.message?.chat?.title || 'Group'));
    return true;
  }

  // Yakeen Subject Detail Cards (`ykcard:{idx}:{subject}`)
  if (data.startsWith('ykcard:')) {
    const [, idxStr, subKey] = data.split(':');
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(renderYakeenSubjectDetailCard(Number(idxStr || 0), subKey || 'physics'));
    return true;
  }

  // Yakeen Announcer Pro (`ykpro:tog|time|sendnow`)
  if (data.startsWith('ykpro:') && data !== 'ykpro:home') {
    if (!owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
      return true;
    }
    const act = data.split(':')[1];
    const cfg = await loadYakeenAnnounceCfg();
    if (act === 'tog') {
      cfg.enabled = !cfg.enabled;
      await kv.set(YKPRO_CFG_KEY, cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Auto-Announce → ${cfg.enabled ? 'ON' : 'OFF'}` }).catch(() => {});
    } else if (act === 'time') {
      const times = ['06:30', '07:30', '08:00', '09:00', '20:00'];
      cfg.postTime = times[(times.indexOf(cfg.postTime) + 1) % times.length];
      await kv.set(YKPRO_CFG_KEY, cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Announce Time → ${cfg.postTime} IST` }).catch(() => {});
    } else if (act === 'sendnow') {
      const n = await broadcastUpcomingYakeenTest();
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🚀 Announced upcoming test to ${n} group(s)!`, show_alert: true }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderYakeenAnnouncerProStudio());
    return true;
  }

  return false;
}

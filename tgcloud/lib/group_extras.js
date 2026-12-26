import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq } from 'sdk/db';
import { promoCampaigns, users } from '../schema.js';
import { escapeHtml, isOwner, nowSec, safeRun } from './config.js';

// ── 1. FIRST-3 POINTS CLAIM (`/first3 [points]`) ──
const F3_KEY = (chatId, cid) => `elisha:f3:${chatId}:${cid}`;

export async function launchFirst3Claim(chatId, threadId = 0, rewardPts = 25) {
  const cid = Date.now().toString(36);
  const pts = Math.max(5, Math.min(500, Number(rewardPts || 25)));
  await kv.set(F3_KEY(chatId, cid), { pts, winners: [] }, { ttl: 3600 * 6 }).catch(() => {});
  const text =
    '⚡ <b>FIRST-3 FASTEST CLAIM DROP!</b> 🏆\n' +
    '━━━━━━━━━━━━━━━━━━\n' +
    `🎁 <b>Reward:</b> <code>+${pts} Points</code> each for the <b>first 3 scholars</b> who tap below!\n\n` +
    '🥇 1. <i>Waiting...</i>\n' +
    '🥈 2. <i>Waiting...</i>\n' +
    '🥉 3. <i>Waiting...</i>';
  await api.sendMessage({
    chat_id: chatId,
    text,
    parse_mode: 'HTML',
    reply_markup: { inline_keyboard: [[{ text: `⚡ Claim +${pts} Points (0/3)`, callback_data: `f3:${cid}` }]] },
    ...(threadId ? { message_thread_id: threadId } : {}),
  }).catch(() => {});
}

export async function handleFirst3Callback(cq) {
  const data = String(cq.data || '');
  if (!data.startsWith('f3:')) return false;
  const cid = data.slice(3);
  const chatId = cq.message?.chat?.id;
  const uid = cq.from?.id || 0;
  const name = cq.from?.first_name || 'Scholar';

  const rec = await kv.get(F3_KEY(chatId, cid)).catch(() => null);
  if (!rec) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: '⏰ This First-3 drop has expired!', show_alert: true }).catch(() => {});
    return true;
  }
  if (rec.winners.some((w) => w.uid === uid)) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: '✅ Tumne pehle hi claim kar liya hai!', show_alert: true }).catch(() => {});
    return true;
  }
  if (rec.winners.length >= 3) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: '😅 All 3 slots already claimed!', show_alert: true }).catch(() => {});
    return true;
  }

  rec.winners.push({ uid, name });
  await kv.set(F3_KEY(chatId, cid), rec, { ttl: 3600 * 6 }).catch(() => {});
  await safeRun(db.run('UPDATE users SET points = points + :p, bonus_points = bonus_points + :p WHERE id = :id', { ':p': rec.pts, ':id': uid }));

  const medals = ['🥇', '🥈', '🥉'];
  const rows = [0, 1, 2].map((i) =>
    rec.winners[i]
      ? `${medals[i]} ${i + 1}. <b>${escapeHtml(rec.winners[i].name)}</b> (+${rec.pts} pts ✅)`
      : `${medals[i]} ${i + 1}. <i>Waiting...</i>`
  );
  const done = rec.winners.length >= 3;
  const text =
    `${done ? '🏆 <b>FIRST-3 CLAIM COMPLETE!</b>' : '⚡ <b>FIRST-3 FASTEST CLAIM DROP!</b> 🏆'}\n` +
    '━━━━━━━━━━━━━━━━━━\n' +
    `🎁 <b>Reward:</b> <code>+${rec.pts} Points</code>\n\n` +
    rows.join('\n');

  await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🎉 Congrats! You claimed +${rec.pts} Points!`, show_alert: true }).catch(() => {});
  await api.editMessageText({
    chat_id: chatId,
    message_id: cq.message.message_id,
    text,
    parse_mode: 'HTML',
    reply_markup: done ? { inline_keyboard: [] } : { inline_keyboard: [[{ text: `⚡ Claim +${rec.pts} Points (${rec.winners.length}/3)`, callback_data: `f3:${cid}` }]] },
  }).catch(() => {});
  return true;
}

// ── 2. GROUP JOIN CAPTCHA (`cap:{uid}`) ──
export async function handleCaptchaCallback(cq) {
  const data = String(cq.data || '');
  if (!data.startsWith('cap:')) return false;
  const targetUid = Number(data.slice(4) || 0);
  const clicker = cq.from?.id || 0;
  if (targetUid && clicker !== targetUid && !(await isOwner(clicker))) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🔒 Yeh Captcha sirf naye member ke liye hai!', show_alert: true }).catch(() => {});
    return true;
  }
  await api.restrictChatMember({
    chat_id: cq.message.chat.id,
    user_id: targetUid || clicker,
    permissions: {
      can_send_messages: true,
      can_send_photos: true,
      can_send_videos: true,
      can_send_other_messages: true,
      can_add_web_page_previews: true,
    },
  }).catch(() => {});
  await api.answerCallbackQuery({ callback_query_id: cq.id, text: '✅ Verified! Welcome to the group ✨' }).catch(() => {});
  await api.deleteMessage({ chat_id: cq.message.chat.id, message_id: cq.message.message_id }).catch(() => {});
  return true;
}

// ── 3. INTERACTIVE PROMO HUB MANAGER (`prm:*`) ──
export async function renderInteractivePromoHub() {
  const list = await db.select().from(promoCampaigns).all().catch(() => []);
  const lines = [];
  const kb = [];
  for (const c of list.slice(0, 10)) {
    let d = {};
    try { d = JSON.parse(c.dataJson || '{}'); } catch { d = {}; }
    const nm = String(d.name || d.title || `Campaign #${c.id}`).slice(0, 22);
    lines.push(`• <b>#${c.id}</b> ${escapeHtml(nm)} — ${c.enabled ? '🟢 Active' : '⚪ Paused'}`);
    kb.push([
      { text: `${c.enabled ? '⏸' : '▶️'} #${c.id}`, callback_data: `prm:tog:${c.id}` },
      { text: `🚀 Post`, callback_data: `prm:send:${c.id}` },
      { text: `✨ AI`, callback_data: `prm:ai:${c.id}` },
      { text: `🗑`, callback_data: `prm:del:${c.id}` },
    ]);
  }
  kb.push([{ text: '➕ Create New Campaign', callback_data: 'prm:new' }]);
  kb.push([{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }]);
  return {
    text:
      `📣 <b>ELISHA PROMO HUB PRO (${list.length} Campaigns)</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      (lines.length ? lines.join('\n') : '<i>No campaigns saved yet.</i>') +
      '\n\n<b>DM Broadcast:</b> Reply to any message in DM with <code>/broadcast</code> (safe 20-user chunks).',
    reply_markup: { inline_keyboard: kb },
  };
}

export async function handlePromoCallback(cq) {
  const data = String(cq.data || '');
  if (!data.startsWith('prm:')) return false;
  if (!(await isOwner(cq.from?.id || 0))) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
    return true;
  }
  const [, act, idStr] = data.split(':');
  const cid = Number(idStr || 0);
  const c = await db.select().from(promoCampaigns).where(eq(promoCampaigns.id, cid)).get().catch(() => null);
  if (!c) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Campaign not found', show_alert: true }).catch(() => {});
    return true;
  }

  if (act === 'tog') {
    await safeRun(db.update(promoCampaigns).set({ enabled: !c.enabled, nextRunTs: nowSec() + 60 }).where(eq(promoCampaigns.id, cid)));
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: !c.enabled ? '▶️ Campaign Resumed!' : '⏸ Campaign Paused!' }).catch(() => {});
    const v = await renderInteractivePromoHub();
    await api.editMessageText({ chat_id: cq.message.chat.id, message_id: cq.message.message_id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  if (act === 'send') {
    let d = {};
    try { d = JSON.parse(c.dataJson || '{}'); } catch { d = {}; }
    const targets = Array.isArray(d.chat_ids) ? d.chat_ids : (d.chat_id ? [d.chat_id] : []);
    const txt = String(d.text || d.message || '').trim();
    let sent = 0;
    if (txt && targets.length) {
      for (const tid of targets.slice(0, 10)) {
        try {
          await api.sendMessage({ chat_id: Number(tid), text: txt, parse_mode: 'HTML', disable_web_page_preview: true, ...(d.button ? { reply_markup: { inline_keyboard: [[d.button]] } } : {}) });
          sent += 1;
        } catch {
          // skip
        }
      }
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🚀 Posted Campaign #${cid} to ${sent} target(s)!`, show_alert: true }).catch(() => {});
    return true;
  }
  return true;
}

import { markStarsInvoicePaid, matchStarsPayment } from './miniapp_stars.js';
import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq } from 'sdk/db';
import {
  groups,
  miniappUsers,
  totalSilenceSettings,
  quietModeSettings,
  approvedMembers,
  groupWarnings,
  bannedWords,
} from '../schema.js';
import {
  escapeHtml,
  formatMinuteClock,
  getEnv,
  getGroupSettingsMap,
  isOwner,
  notifyOwnerDm,
  nowSec,
  safeRun,
  safeSlice,
  setEnvMap,
} from './config.js';
import { hydrateAdvSettings } from './settings_ui.js';
import { getRealReplyUser } from './approve_perms.js';
import { isTagStopped, loadTagBlastCfg, setTagStopFlag } from './phase13_studios.js';

const MODES_KV_KEY = 'elisha:native_modes_v64';

// 1. SYNC BOT MENU BUTTON + INSTANT TELEGRAM STARS UNLOCK (File #64: miniapp_command.py)
export async function syncBotMenuButton(url) {
  const clean = String(url || '').trim();
  if (!clean.startsWith('https://')) return false;
  try {
    await api.setChatMenuButton({
      menu_button: {
        type: 'web_app',
        text: '✨ELISHA ACADEMY',
        web_app: { url: clean },
      },
    });
    return true;
  } catch {
    return false;
  }
}

export async function handleSuccessfulStarsPayment(msg) {
  const sp = msg?.successful_payment;
  const uid = msg?.from?.id || 0;
  if (!sp) return false;
  const invoice = await matchStarsPayment(sp, uid, false);
  if (!invoice || invoice.paid_at != null) return true;
  const payload = sp.invoice_payload;
  const stars = sp.total_amount;
  const name = escapeHtml(safeSlice(msg.from?.first_name || 'Scholar', 40));

  // Write access before marking the invoice paid so a repeated delivery can
  // safely finish the grant after a failed SQLite request.
  await db.insert(miniappUsers)
    .values({ userId: uid, username: msg.from?.username || '', firstName: msg.from?.first_name || 'Scholar',
      lastName: msg.from?.last_name || '', hasPass: true, updatedAt: nowSec() })
    .onConflictDoUpdate({ target: miniappUsers.userId, set: { hasPass: true, updatedAt: nowSec() } })
    .run();
  if (!await markStarsInvoicePaid(payload)) return true;

  await api.sendMessage({
    chat_id: msg.chat.id,
    text:
      `🎉 <b>PAYMENT SUCCESSFUL (${stars} ⭐)!</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      'Your <b>ELISHA Scholar Pass</b> is now <b>ACTIVE</b>! ✨\n' +
      'Open <code>/app</code> to access all unlocked mocks, practice sets &amp; vault features.',
    parse_mode: 'HTML',
  }).catch(() => {});

  await notifyOwnerDm(
    `⭐ <b>INSTANT TELEGRAM STARS PAYMENT</b>\n` +
      `• <b>User:</b> ${name} (<code>${uid}</code>)\n` +
      `• <b>Amount:</b> <code>${stars} XTR</code>\n` +
      `• <b>Payload:</b> <code>${escapeHtml(payload)}</code>\n` +
      '• <b>Status:</b> Auto-unlocked Pass ✅'
  );
  return true;
}

// 2. OWNER DM MODERATION DASHBOARD (File #65: mod_dashboard.py)
export async function renderModDashboardGroups(page = 0) {
  const perPage = 8;
  const grpRows = await db.select().from(groups).all().catch(() => []);
  const totalPages = Math.max(1, Math.ceil(grpRows.length / perPage));
  const pg = Math.max(0, Math.min(totalPages - 1, Number(page || 0)));
  const slice = grpRows.slice(pg * perPage, (pg + 1) * perPage);

  const kb = slice.map((g) => [
    { text: `👥 ${safeSlice(g.title || String(g.id), 38)}`, callback_data: `moddash:group:${g.id}` },
  ]);
  const nav = [];
  if (pg > 0) nav.push({ text: '⬅️ Previous', callback_data: `moddash:page:${pg - 1}` });
  if (pg + 1 < totalPages) nav.push({ text: 'Next ➡️', callback_data: `moddash:page:${pg + 1}` });
  if (nav.length) kb.push(nav);
  kb.push([{ text: '🔄 Refresh', callback_data: `moddash:page:${pg}` }, { text: '⬅️ Menu', callback_data: 'mpro:home' }]);

  return {
    text:
      `🛡️ <b>ELISHA MODERATION DASHBOARD (${grpRows.length} Groups)</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `Page <code>${pg + 1}/${totalPages}</code> — Select any group to inspect live moderation, warnings, quiet hours &amp; shields:`,
    reply_markup: { inline_keyboard: kb },
  };
}

export async function renderModDashboardGroupDetail(chatId) {
  const [g, advRaw, ts, qm, apRows, warnRows, bwRows] = await Promise.all([
    db.select().from(groups).where(eq(groups.id, chatId)).get().catch(() => null),
    getGroupSettingsMap(chatId),
    db.select().from(totalSilenceSettings).where(eq(totalSilenceSettings.chatId, chatId)).get().catch(() => null),
    db.select().from(quietModeSettings).where(eq(quietModeSettings.chatId, chatId)).get().catch(() => null),
    db.select().from(approvedMembers).where(eq(approvedMembers.chatId, chatId)).all().catch(() => []),
    db.select().from(groupWarnings).where(eq(groupWarnings.chatId, chatId)).all().catch(() => []),
    db.select().from(bannedWords).where(eq(bannedWords.chatId, chatId)).all().catch(() => []),
  ]);
  const adv = hydrateAdvSettings(advRaw);
  const on = (b) => (b ? '🟢 ON' : '⚪ OFF');
  const title = escapeHtml(g?.title || `Group ${chatId}`);

  const text =
    `🛡️ <b>MODERATION INSPECTOR — ${title}</b>\n` +
    `<code>${chatId}</code>\n` +
    '━━━━━━━━━━━━━━━━━━\n' +
    `• <b>Total Silence:</b> ${on(Boolean(ts?.enabled))}  ·  <b>Emergency Mute:</b> ${on(adv.emergency_mute)}\n` +
    `• <b>Night Mode:</b> ${on(Boolean(qm?.nightEnabled))} (${formatMinuteClock(qm?.nightStartMinute ?? 1380)}–${formatMinuteClock(qm?.nightEndMinute ?? 360)})\n` +
    `• <b>Class Mode:</b> ${on(Boolean(qm?.dayEnabled))} (${formatMinuteClock(qm?.dayStartMinute ?? 540)}–${formatMinuteClock(qm?.dayEndMinute ?? 1020)})\n` +
    `• <b>Anti-Spam:</b> Words ${on(adv.banned_words_enabled)} (${bwRows.length}) · Links ${on(adv.block_links)} · Flood <code>${adv.flood_limit || 'OFF'}</code>\n` +
    `• <b>Anti-Bot Shield:</b> ${on(adv.block_adding_bots)} · <b>Bio-Link:</b> <code>/settings</code>\n` +
    `• <b>Approved Members:</b> <code>${apRows.length}</code>  ·  <b>Warned Users:</b> <code>${warnRows.length}</code>`;

  return {
    text,
    reply_markup: {
      inline_keyboard: [
        [
          { text: ts?.enabled ? '🔊 Disable Silence' : '🤐 Enable Silence', callback_data: `moddash:ts:${chatId}` },
          { text: '⚙️ Open Full Settings', callback_data: `settings_group:${chatId}` },
        ],
        [
          { text: '🔄 Refresh', callback_data: `moddash:group:${chatId}` },
          { text: '⬅️ All Groups', callback_data: 'moddash:groups' },
        ],
      ],
    },
  };
}

// 3. UNIFIED `/modes` NATIVE MODES PRO HUB (File #68: native_modes_pro.py)
export async function loadNativeModes() {
  const saved = await kv.get(MODES_KV_KEY).catch(() => null);
  return saved && typeof saved === 'object'
    ? {
        threaded: saved.threaded !== false,
        inline: saved.inline !== false,
        guard: saved.guard !== false,
        bot2bot: saved.bot2bot !== false,
        secretaryAway: Boolean(saved.secretaryAway),
      }
    : { threaded: true, inline: true, guard: true, bot2bot: true, secretaryAway: false };
}

export async function renderNativeModesHub() {
  const m = await loadNativeModes();
  const st = (b) => (b ? '🟢 ON' : '⚪ OFF');
  return {
    text:
      '🎛️ <b>ELISHA NATIVE MODES PRO MASTER HUB</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• 🧵 <b>Threaded Sidebar AI:</b> ${st(m.threaded)} (<code>/threads</code>, <code>/newthread</code>)\n` +
      `• ⚡ <b>Inline Mode (@Elisha_m_bot):</b> ${st(m.inline)}\n` +
      `• 🪪 <b>Guard Gate Join Verify:</b> ${st(m.guard)}\n` +
      `• 🛡️ <b>Bot-to-Bot Anti-Loop Firewall:</b> ${st(m.bot2bot)}\n` +
      `• 💼 <b>Secretary Away Mode:</b> ${st(m.secretaryAway)}\n\n` +
      '<i>Tap any switch below to toggle live across Serverless edge:</i>',
    reply_markup: {
      inline_keyboard: [
        [
          { text: `🧵 Threaded AI: ${st(m.threaded)}`, callback_data: 'nmmodes:tog:threaded' },
          { text: `⚡ Inline Mode: ${st(m.inline)}`, callback_data: 'nmmodes:tog:inline' },
        ],
        [
          { text: `🪪 Guard Gate: ${st(m.guard)}`, callback_data: 'nmmodes:tog:guard' },
          { text: `🛡️ Bot2Bot: ${st(m.bot2bot)}`, callback_data: 'nmmodes:tog:bot2bot' },
        ],
        [
          { text: `💼 Secretary Away: ${st(m.secretaryAway)}`, callback_data: 'nmmodes:tog:secretaryAway' },
          { text: '📥 DM Inbox', callback_data: 'dmin:ref' },
        ],
        [{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }],
      ],
    },
  };
}

// 4. OWNER-ONLY `/tag1` .. `/tag100` NUMBERED TAGGER (File #70: numbered_tag.py)
export async function tryHandleNumberedTagCommand(msg) {
  if (!msg || !msg.text || !msg.from?.id) return false;
  const uid = msg.from.id;
  const m = msg.text.trim().match(/^\/tag([1-9][0-9]{0,2})(?:@\w+)?(?:\s+([\s\S]*))?$/i);
  if (!m) return false;
  if (!(await isOwner(uid))) return true; // Strictly Owner-only!

  const tbCfg = await loadTagBlastCfg();
  if (!tbCfg.enabled) return true;
  const count = Number(m[1]);
  if (count > tbCfg.cap) {
    await api.sendMessage({ chat_id: msg.chat.id, text: `Maximum allowed right now: /tag${tbCfg.cap} (change via /tagsettings)` }).catch(() => {});
    return true;
  }
  await setTagStopFlag(msg.chat.id, false);

  const chatId = msg.chat.id;
  const threadId = msg.message_thread_id || 0;
  let rest = String(m[2] || '').trim();
  const repUser = getRealReplyUser(msg);
  let mentionHtml = '';

  if (repUser && !(await isOwner(repUser.id))) {
    mentionHtml = `<a href="tg://user?id=${repUser.id}">${escapeHtml(safeSlice(repUser.first_name || 'Member', 24))}</a>`;
  } else if (rest) {
    const firstTok = rest.split(/\s+/)[0];
    if (firstTok.startsWith('@') && firstTok.length > 2) {
      mentionHtml = escapeHtml(firstTok);
      rest = rest.slice(firstTok.length).trim();
    }
  }

  if (!mentionHtml) {
    await api.sendMessage({
      chat_id: chatId,
      text: 'Usage: Reply to a member with <code>/tag5 Aajao quiz shuru!</code> or <code>/tag5 @username hello</code>',
      parse_mode: 'HTML',
      ...(threadId ? { message_thread_id: threadId } : {}),
    }).catch(() => {});
    return true;
  }

  const note = rest ? ` ${escapeHtml(safeSlice(rest, 120))}` : '';
  // Send cleanly (1-15 individual pings, or compact numbered lines if >15 so we never hit Telegram flood limits)
  if (count <= 15) {
    for (let i = 1; i <= count; i++) {
      if (await isTagStopped(chatId)) break;
      await api.sendMessage({
        chat_id: chatId,
        text: `${i}. ${mentionHtml}${note}`,
        parse_mode: 'HTML',
        ...(threadId ? { message_thread_id: threadId } : {}),
      }).catch(() => {});
    }
  } else {
    const chunkSize = 25;
    for (let start = 1; start <= count; start += chunkSize) {
      const end = Math.min(count, start + chunkSize - 1);
      const lines = [];
      for (let i = start; i <= end; i++) lines.push(`${i}. ${mentionHtml}${note}`);
      await api.sendMessage({
        chat_id: chatId,
        text: lines.join('\n'),
        parse_mode: 'HTML',
        ...(threadId ? { message_thread_id: threadId } : {}),
      }).catch(() => {});
    }
  }
  return true;
}

// 5. PHASE 7 CALLBACK ROUTER (`moddash:`, `nmmodes:`)
export async function handlePhase7Callback(cq) {
  const data = String(cq.data || '');
  const uid = cq.from?.id || 0;
  if (!data.startsWith('moddash:') && !data.startsWith('nmmodes:')) return false;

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
      reply_markup: v.reply_markup,
    }).catch(() => {});
  };

  if (data.startsWith('moddash:')) {
    const parts = data.split(':');
    const act = parts[1];
    if (act === 'groups' || act === 'refresh') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderModDashboardGroups(0));
    } else if (act === 'page') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderModDashboardGroups(Number(parts[2] || 0)));
    } else if (act === 'group' && parts[2]) {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderModDashboardGroupDetail(Number(parts[2])));
    } else if (act === 'ts' && parts[2]) {
      const cid = Number(parts[2]);
      const cur = await db.select().from(totalSilenceSettings).where(eq(totalSilenceSettings.chatId, cid)).get().catch(() => null);
      const next = !(cur && cur.enabled);
      await safeRun(db.insert(totalSilenceSettings).values({ chatId: cid, enabled: next, updatedAt: nowSec() }).onConflictDoUpdate({ target: totalSilenceSettings.chatId, set: { enabled: next, updatedAt: nowSec() } }));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: next ? '🤐 Total Silence ON' : '🔊 Total Silence OFF' }).catch(() => {});
      await edit(await renderModDashboardGroupDetail(cid));
    }
    return true;
  }

  if (data.startsWith('nmmodes:')) {
    const [, act, key] = data.split(':');
    if (act === 'tog' && key) {
      const m = await loadNativeModes();
      m[key] = !Boolean(m[key]);
      await kv.set(MODES_KV_KEY, m).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `${key} → ${m[key] ? 'ON' : 'OFF'}` }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderNativeModesHub());
    return true;
  }

  return true;
}

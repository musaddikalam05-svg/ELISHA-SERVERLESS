import { api, db, kv } from 'sdk';
import { escapeHtml, getOwnerIds, isChatAdmin, isOwner } from '../config.js';
import { isApprovedMember } from '../moderation.js';
import { extractSettingsHtml } from '../settings_customizer.js';
import { askElishaAi } from '../ai_client.js';
import { antispamSettings } from './antispam_controls.js';
import { member, moderate, protectedMember } from './moderation_shield.js';
import { aiProfanity, auditWords, instantProfanity, matchManual } from './profanity.js';
import { answer, button, deleteMessage, edit, fullName, groupMessage, jumpLink, markup, mention, send } from './shared.js';

const heading = '🚨 <b>Banned word violation detected — review needed</b>';
const link = /(?:https?:\/\/\S+|www\.\S+|(?:t|telegram)\.(?:me|dog)\/\S+|\b[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.(?:com|net|org|in|io|me|co|gg|xyz|site|online|live|app|dev|link|ly|to)(?:\/\S*)?\b)/i;
export const hasModerationLink = msg => [...(msg.entities || []), ...(msg.caption_entities || [])].some(ent => ['url', 'text_link'].includes(ent.type)) || link.test(msg.text || msg.caption || '');
const pair = (chatId, userId) => ({ ':c': chatId, ':u': userId });
const now = () => new Date().toISOString();
const words = async () => (await db.all('SELECT word FROM banned_words WHERE chat_id=0 ORDER BY id ASC, rowid ASC')).map(row => row.word);
const duration = async () => (await db.get('SELECT mute_seconds FROM ban_word_settings WHERE id=1'))?.mute_seconds || 1800;
const fmt = seconds => seconds % 86400 === 0 ? seconds / 86400 + 'd' : seconds % 3600 === 0 ? seconds / 3600 + 'h' : Math.floor(seconds / 60) + 'm';

export async function saveActiveMute(chatId, userId, seconds) {
  await db.run(`INSERT INTO ban_word_mutes (chat_id,user_id,expires_at) VALUES (:c,:u,:t)
    ON CONFLICT(chat_id,user_id) DO UPDATE SET expires_at=excluded.expires_at`,
  { ...pair(chatId, userId), ':t': new Date(Date.now() + seconds * 1000).toISOString() });
}

export async function activeMute(chatId, userId) {
  const row = await db.get('SELECT expires_at FROM ban_word_mutes WHERE chat_id=:c AND user_id=:u', pair(chatId, userId));
  const expiry = Date.parse(row?.expires_at);
  if (expiry > Date.now()) return true;
  if (row) await db.run('DELETE FROM ban_word_mutes WHERE chat_id=:c AND user_id=:u AND expires_at=:t', { ...pair(chatId, userId), ':t': row.expires_at });
  return false;
}

export async function ownerActionNotice(chatId, title, action, userId, name, actor, source, thread) {
  if (!actor) return;
  const topic = thread > 1 ? ` · Topic <code>#${thread}</code>` : '';
  const text = `🛡️ <b>MODERATION ACTION ALERT</b>\n━━━━━━━━━━━━━━━━━━━━\n• <b>Action:</b> ${escapeHtml(action)}\n• <b>User:</b> ${mention(userId, name)} (<code>${userId}</code>)\n• <b>Group:</b> ${escapeHtml(title || String(chatId))} (<code>${chatId}</code>${topic})\n• <b>Source:</b> <i>${escapeHtml(source)}</i>`;
  for (const owner of await getOwnerIds()) await api.sendMessage({
    chat_id: owner, text, parse_mode: 'HTML', disable_web_page_preview: true,
    reply_markup: markup([[button('Who 🤨', `bwwho:${chatId}:${actor}`, 'primary')]]),
  }).catch(() => {});
}

export async function handleBanWordsMessage(msg) {
  const raw = msg.text || msg.caption || '';
  if (!groupMessage(msg) || !msg.from || msg.from.is_bot || !raw || hasModerationLink(msg) || await isOwner(msg.from.id)) return false;
  const cid = msg.chat.id, uid = msg.from.id;
  const cfg = await antispamSettings(cid);
  if (!cfg.banned_words_enabled || await activeMute(cid, uid) || await isApprovedMember(cid, uid)) return false;
  const target = await member(cid, uid);
  if (!target || ['administrator', 'creator'].includes(target.status)) return false;
  const manual = matchManual(raw, await words());
  if (!manual && !(cfg.bw_ai_detect && (instantProfanity(raw) || await aiProfanity(raw)))) return false;
  await deleteMessage(msg);
  const { rows: [review] } = await db.run('INSERT INTO ban_word_reviews (chat_id,user_id,source_text,created_at) VALUES (:c,:u,:s,:t) RETURNING id',
    { ...pair(cid, uid), ':s': raw.slice(0, 4000), ':t': now() }).catch(() => ({ rows: [] }));
  const action = cfg.bw_punishment;
  let status = '🗑️ Message deleted.';
  if (action !== 'delete') {
    const seconds = cfg.bw_mute_minutes ? cfg.bw_mute_minutes * 60 : await duration();
    try {
      if (!await moderate(cid, uid, action, { seconds, snapshot: target })) throw new Error('Permission denied');
      if (action === 'mute') {
        await saveActiveMute(cid, uid, seconds);
        status = `🔇 Restricted for ${fmt(seconds)}.`;
      } else status = action === 'ban' ? '🚫 Member banned from group.' : '👢 Member kicked from group.';
    } catch {
      status = `⚠️ ${{ mute: 'Restriction', ban: 'Ban', kick: 'Kick' }[action]} failed. Check bot admin permissions.`;
    }
  }
  const lines = [heading, '', `👤 ${mention(uid, msg.from.first_name || 'User')}`, `📍 Group: ${escapeHtml(msg.chat.title || 'Group')}`,
    manual ? '💬 Using a banned word detected' : '🤖 Smart AI detected abusive/profane language', status];
  const jump = jumpLink(msg);
  if (jump) lines.push('', `<a href="${jump}">🔗 Jump to message</a>`);
  const rows = [];
  if (review) rows.push([button('🔎 Admin Review', `bwreview:${review.id}`)]);
  if (['mute', 'delete'].includes(action)) rows.push([
    button('🔓 Unmute', `bw:unmute:${cid}:${uid}`), button('🚫 Ban', `bw:ban:${cid}:${uid}`), button('👢 Kick', `bw:kick:${cid}:${uid}`),
  ]);
  await send(msg, lines.join('\n'), { thread: msg.message_thread_id, reply_markup: rows.length ? markup(rows) : undefined }).catch(() => {});
  return true;
}

function parseWords(text) {
  const lines = text.split(/\r?\n/);
  if (/^\/(?:addban|delban)/i.test(lines[0].trim())) lines.shift();
  const seen = new Set();
  return lines.join('\n').split(/[,;\s]+/).map(word => word.replace(/^[`"']+|[`"']+$/g, '')).filter(word => {
    const key = word.toLowerCase().replaceAll('ß', 'ss').replaceAll('ς', 'σ');
    if (!word || seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

async function cleanBanList(startup = false) {
  const all = await words();
  const { ai_covered: ai, not_abuse: mild, keep } = await auditWords(all);
  for (const item of [...ai, ...mild]) await db.run('DELETE FROM banned_words WHERE chat_id=0 AND word=:w COLLATE NOCASE', { ':w': item });
  const lines = [
    startup ? '🧹 <b>BAN LIST AUTO-CLEANED ON BOOT (v82.2)</b>' : '🧹 <b>ELISHA BAN LIST SMART CLEANUP</b>', '━━━━━━━━━━━━━━━━━━━━',
    `• <b>Scanned Manual Words:</b> <code>${all.length}</code>`,
    `• 🤖 <b>Removed (AI Auto-Detects):</b> <code>${ai.length}</code>`,
    `• 😊 <b>Removed (Not Hard Abuse):</b> <code>${mild.length}</code>`,
    `• 📌 <b>Remaining Manual Words:</b> <code>${keep.length}</code>`,
  ];
  for (const [items, max, label] of [[mild, 15, '😊 Non-Abuse Removed'], [ai, 15, '🤖 Handled by Smart AI Now (Removed from Manual)'], [keep, 20, '📌 Kept Custom Words']]) {
    if (items.length) lines.push(`\n<b>${label}:</b>\n<blockquote>${items.slice(0, max).map(escapeHtml).join(', ')}${items.length > max ? ` (+${items.length - max} more)` : ''}</blockquote>`);
  }
  if (!keep.length) lines.push('\n✅ <i>Manual list is now 100% clean — Smart AI handles all abusive galis automatically!</i>');
  return { total: all.length, text: lines.join('\n'), reply_markup: keep.length ? markup([[button('🗑️ Clear Remaining Manual Words', 'bwclean:clearall')]]) : undefined };
}

export async function handleBanWordsCommand(msg, command, args = '') {
  if (!['addban', 'delban', 'listban', 'setbanmute', 'banmutestatus', 'cleanban'].includes(command)) return false;
  if (msg.chat.type !== 'private' || !await isOwner(msg.from?.id)) return true;
  const reply = (text, html = true, reply_markup) => send(msg, text, { reply: true, html, reply_markup });
  if (command === 'addban' || command === 'delban') {
    const items = parseWords(msg.text);
    const add = command === 'addban';
    if (!items.length) {
      await reply(add ? '🙂‍↔️ No words found.\n\nUse:\n/addban\nword1\nword2\nword3' : '🙂‍↔️ Give the words to remove.', false);
      return true;
    }
    const changed = [];
    for (const item of items) {
      const result = add ? await db.run(`INSERT OR IGNORE INTO banned_words (chat_id,word,id,created_at)
        SELECT 0,:w,(SELECT COALESCE(MAX(id),0)+1 FROM banned_words),:t WHERE NOT EXISTS
        (SELECT 1 FROM banned_words WHERE chat_id=0 AND word=:w COLLATE NOCASE)`, { ':w': item, ':t': now() })
        : await db.run('DELETE FROM banned_words WHERE chat_id=0 AND word=:w COLLATE NOCASE', { ':w': item });
      if (result.rowsAffected) changed.push(item);
    }
    const lines = [add ? `✅ <b>${changed.length} new banned word(s) added.</b>` : `✅ Removed: <b>${changed.length}</b>`];
    if (changed.length) lines.push(changed.map(item => `${add ? '🚫' : '🗑️'} <code>${escapeHtml(item)}</code>`).join('\n'));
    if (items.length > changed.length) lines.push(`${add ? '♻️ Already existed / duplicate:' : 'ℹ️ Not found:'} <b>${items.length - changed.length}</b>`);
    await reply(lines.join('\n'));
  } else if (command === 'listban') {
    const all = await words();
    if (!all.length) await reply('📭 No banned words configured.', false);
    else {
      const lines = ['🚫 <b>Banned Words</b>', `⏱ Restriction duration: <b>${fmt(await duration())}</b>`, '',
        ...all.map((word, index) => `${index + 1}. <code>${escapeHtml(word)}</code>`)];
      let chunk = '';
      for (const line of lines) {
        if (chunk.length + line.length + 1 > 3900 && chunk) { await reply(chunk); chunk = ''; }
        chunk += (chunk ? '\n' : '') + line;
      }
      if (chunk) await reply(chunk);
    }
  } else if (command === 'banmutestatus') {
    await reply(`⏱ Current restriction duration: <b>${fmt(await duration())}</b>`);
  } else if (command === 'setbanmute') {
    const match = args.trim().toLowerCase().match(/^(\d+)\s*([mhd])$/);
    const seconds = match ? Number(match[1]) * { m: 60, h: 3600, d: 86400 }[match[2]] : 0;
    if (!args.trim()) await reply('⏱ Current restriction duration: 30m\n\nExamples:\n/setbanmute 30m\n/setbanmute 1h\n/setbanmute 2h\n/setbanmute 90m', false);
    else if (!seconds || seconds > 2592000) await reply('🙂‍↔️ Invalid duration.', false);
    else {
      await db.run(`INSERT INTO ban_word_settings (id,mute_seconds) VALUES (1,:s)
        ON CONFLICT(id) DO UPDATE SET mute_seconds=excluded.mute_seconds`, { ':s': seconds });
      await reply(`✅ Restriction duration set to <b>${fmt(seconds)}</b>.`);
    }
  } else {
    const status = await reply('🔍 Auditing manual banned words list (AI-covered + non-abuse)...', false);
    const report = await cleanBanList();
    try {
      await edit({ message: { chat: msg.chat, message_id: status.message_id } }, report.text, report.reply_markup);
    } catch {
      await reply(report.text, true, report.reply_markup);
    }
  }
  return true;
}

async function review(cq, rawId) {
  const id = Number(rawId);
  if (!id) return answer(cq, '🙂‍↔️ Invalid review.', true);
  if (!cq.message) return answer(cq, '🙂‍↔️ Review unavailable.', true);
  const chatId = cq.message.chat.id;
  if (!await isChatAdmin(chatId, cq.from.id)) return answer(cq, '🚫 Only group admins can use this.', true);
  const row = await db.get('SELECT source_text FROM ban_word_reviews WHERE id=:id AND chat_id=:c', { ':id': id, ':c': chatId });
  if (!row) return answer(cq, '🙂‍↔️ Review data expired or unavailable.', true);
  const prompt = `You are Elisha, a neutral Telegram group moderation assistant.\n\nReview the following deleted message for a group admin.\nDo not repeat the message, banned word, slurs, or offensive content.\nDo not identify the user as guilty.\nGive a short, factual review in maximum 160 characters.\nMention only the likely category and recommended admin attention.\n\nDeleted message:\n${row.source_text.slice(0, 4000)}`;
  const ai = await askElishaAi({ chatId, prompt, maxTokens: 100 }).catch(() => null);
  const result = ai?.text?.trim().replace(/\s+/g, ' ') || 'AI review is temporarily unavailable.';
  await answer(cq, `📝 Message: ${row.source_text.trim().replace(/\s+/g, ' ')}\n\n🤖 AI: ${result.slice(0, 180)}`.slice(0, 195), true);
}

export async function handleBanWordsCallback(cq) {
  const [prefix, arg, second, third] = String(cq.data).split(':');
  if (!['bw', 'bwreview', 'bwtheme', 'bwwho', 'bwclean'].includes(prefix)) return false;
  if (prefix === 'bwreview') await review(cq, arg);
  if (prefix === 'bwclean') {
    if (!await isOwner(cq.from.id)) await answer(cq, '⛔ Owner only.', true);
    else if (arg === 'clearall') {
      const { rowsAffected } = await db.run('DELETE FROM banned_words WHERE chat_id=0');
      await answer(cq, `🗑️ Cleared ${rowsAffected} remaining word(s)!`, true);
      await edit(cq, `✅ <b>Cleared all ${rowsAffected} remaining manual banned word(s)!</b>\n\n🤖 Smart AI Profanity Guard is active for hard abusive galis only — casual words like <i>pagal</i> will never be muted.`).catch(() => {});
    }
  }
  if (prefix === 'bwwho') {
    const cid = Number(arg), admin = Number(second);
    if (!await isOwner(cq.from.id)) await answer(cq, '🔒 Only 𓆩𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴𓆪 can use this button.', true);
    else if (!cid || !admin) await answer(cq, 'Invalid admin details.', true);
    else if (!cq.message || (cq.message.chat.type !== 'private' && cq.message.chat.id !== cid)) await answer(cq, 'This notification is unavailable.', true);
    else {
      const user = (await member(cid, admin))?.user || await api.getChat({ chat_id: admin }).catch(() => null);
      await answer(cq, `👮 Action by admin: ${user?.first_name ? fullName(user) : 'Unknown admin'} (ID: ${admin})`.slice(0, 195), true);
    }
  }
  if (prefix === 'bwtheme') {
    const cid = Number(arg);
    if (!cid || !Number(second)) await answer(cq, 'Invalid theme button.', true);
    else if (cq.message?.chat.id !== cid) await answer(cq, 'This notification is no longer valid.', true);
    else if (!await isChatAdmin(cid, cq.from.id)) await answer(cq, '🚫 Only group admins can change the notification theme.', true);
    else {
      try {
        await db.run(`INSERT INTO ban_word_settings (id,notification_theme) VALUES (1,'alert')
          ON CONFLICT(id) DO UPDATE SET notification_theme='alert'`);
      } catch {
        await answer(cq, 'Could not save the theme. Try again.', true);
        return true;
      }
      const rows = (cq.message.reply_markup?.inline_keyboard || []).map(row => row.map(btn => btn.callback_data?.startsWith('bwtheme:') ? { ...btn, text: '🎨 Theme: Alert' } : btn));
      try {
        const body = extractSettingsHtml(cq.message).split('\n').slice(1).join('\n').trim();
        await edit(cq, body ? heading + '\n\n' + body : heading, markup(rows));
        await answer(cq, '🎨 Theme changed to Alert.');
      } catch {
        await answer(cq, 'Theme saved as Alert, but this message could not be refreshed.', true);
      }
    }
  }
  if (prefix === 'bw') {
    const cid = Number(second), uid = Number(third);
    if (!cid || !uid) await answer(cq, '🙂‍↔️ Invalid action.', true);
    else if (!await isChatAdmin(cid, cq.from.id)) await answer(cq, '🚫 Only group admins can use this.', true);
    else {
      const target = await member(cid, uid);
      if (await protectedMember(cid, uid, target)) {
        await answer(cq, target?.status === 'creator' ? '👑 Group owner cannot be moderated.' : target?.status === 'administrator' ? '🛡️ Another administrator cannot be moderated.' : '🛡️ This user is protected.', true);
        return true;
      }
      const labels = { unmute: '✅ Unmuted', ban: '🚫 Banned', kick: '👢 Kicked' };
      if (!Object.hasOwn(labels, arg)) { await answer(cq, '🙂‍↔️ Unknown action.', true); return true; }
      try {
        if (!await moderate(cid, uid, arg, { snapshot: target })) throw new Error('Permission denied');
        const label = labels[arg] + ' by an admin';
        const name = target?.user ? fullName(target.user) : 'User';
        const group = cq.message?.chat.title || 'Group';
        const thread = cq.message?.message_thread_id;
        if (cq.message) await edit(cq, `✅ <b>Moderation action completed</b>\n\n👤 ${mention(uid, name)}\n📍 Group: ${escapeHtml(group)}\n💬 Using a banned word detected\n\n${label}.`);
        if (arg === 'unmute') await send({ chat: { id: cid } }, `🔊 ${mention(uid, name)} was unmuted by an admin.`, { thread });
        await ownerActionNotice(cid, group, label, uid, name, cq.from.id, 'Banned word alert', thread);
        await answer(cq, '✅ Action completed.');
      } catch {
        await answer(cq, '🙂‍↔️ Action failed. Check my admin permissions.', true);
      }
    }
  }
  return true;
}

export async function runBanListAutoclean() {
  const status = await db.get('SELECT autoclean_v82_2 FROM ban_word_settings WHERE id=1');
  if (status?.autoclean_v82_2) return;
  const key = 'phase4:banlist-autoclean';
  if (!await kv.add(key, 1, { ttl: 300 })) return;
  try {
    const state = await db.get('SELECT autoclean_v82_2 FROM ban_word_settings WHERE id=1');
    if (state?.autoclean_v82_2) return;
    const report = await cleanBanList(true);
    await db.run(`INSERT INTO ban_word_settings (id,autoclean_v82_2) VALUES (1,1)
      ON CONFLICT(id) DO UPDATE SET autoclean_v82_2=1`);
    if (report.total) {
      const [owner] = await getOwnerIds();
      await api.sendMessage({ chat_id: owner, text: report.text, parse_mode: 'HTML', reply_markup: report.reply_markup }).catch(() => {});
    }
  } finally {
    await kv.delete(key);
  }
}

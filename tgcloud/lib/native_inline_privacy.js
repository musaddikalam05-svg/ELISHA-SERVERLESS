import { verifyWhisperChannel } from './native_channel_verification.js';
import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { escapeHtml, isOwner, safeSlice } from './config.js';
import { renderNameHistoryTabs } from './deep_p7_books_fwd_inline.js';

const target = '(?:@[A-Za-z0-9_]{3,32}|-100\\d{5,15}|\\d{5,15}|(?:https?://)?(?:www\\.)?(?:t|telegram)\\.(?:me|dog)/(?:c/\\d{5,15}(?:/\\d+)?|[A-Za-z][A-Za-z0-9_]{3,31}(?:/\\d+)?))';
const targets = target + '(?:,' + target + '){0,4}';
const startsWithTargets = new RegExp('^(' + targets + ')\\s+(.+)$', 'is');
const endsWithTargets = new RegExp('^(.+?)\\s+(' + targets + ')$', 'is');
const targetsOnly = new RegExp('^(?:(?:whisper|wh|burn|anon|aburn)\\s+)?' + targets + '$', 'i');
const reserved = /^(?:history|chathistory|chat|ch|name|names|uname|username|sg|sangmata|nh|unh|whois|info|quiz|mcq|test|syllabus|yakeen|planner|series|udaan|khamosh|ask)\b/i;
const modes = {
  burn: ['🔥 Burn whisper', '💨 Disappears for good once read · Supports Users & Channel IDs', '🔥', 'Burn-after-reading whisper'],
  anon: ['🎭 Anonymous whisper', '👀 Hides sender · Works for Users, @Channels & -100 Channel IDs', '🎭', 'Anonymous whisper'],
  normal: ['🔒 Secret whisper', null, '🔒', 'Secret whisper'],
  anon_burn: ['🎭🔥 Anonymous burn', '👀 Hidden sender + disappears forever after reading', '🎭', 'Anonymous burn whisper'],
};
const key = (id) => 'native-inline-whisper:' + id;
const button = (text, switch_inline_query_current_chat) => ({ text, switch_inline_query_current_chat });

export function parseInlineWhisper(query) {
  const text = query.trim();
  if (reserved.test(text)) return null;
  const prefix = /^(whisper|wh|burn|bwh|anon|awh|aburn|anonburn)\s+(.+)$/is.exec(text);
  const command = prefix?.[1].toLowerCase();
  const preference = ({ burn: 'burn', bwh: 'burn', anon: 'anon', awh: 'anon', aburn: 'anon_burn', anonburn: 'anon_burn' })[command]
    || (command ? 'normal' : '');
  const rest = prefix?.[2].trim() || text;
  const head = startsWithTargets.exec(rest);
  const tail = head ? null : endsWithTargets.exec(rest);
  const bare = prefix && !head && !tail ? /^([A-Za-z][A-Za-z0-9_]{2,31})\s+(.+)$/s.exec(rest) : null;
  const refs = head?.[1] || tail?.[2] || (bare && '@' + bare[1]);
  const secret = (head?.[2] || tail?.[1] || bare?.[2] || '').trim();
  return refs && secret ? { preference, refs: refs.split(','), secret } : null;
}

function normalizeTarget(ref) {
  const path = /^(?:https?:\/\/)?(?:www\.)?(?:t|telegram)\.(?:me|dog)\/(?:(c)\/)?([^/]+)/i.exec(ref);
  if (path?.[1]) return '-100' + path[2];
  return path ? '@' + path[2] : ref;
}

async function findUser(ref) {
  const normalized = normalizeTarget(ref);
  const userId = /^\d+$/.test(normalized) ? Number(normalized) : null;
  const username = normalized.replace(/^@/, '').toLowerCase();
  const row = await db.get(
    userId ? 'SELECT id, username, first_name, last_name FROM users WHERE id = :ref'
      : "SELECT id, username, first_name, last_name FROM users WHERE LOWER(LTRIM(username, '@')) = :ref",
    { ':ref': userId || username },
  ).catch(() => null);
  return row ? {
    id: row.id, username: row.username || username,
    label: [row.first_name, row.last_name].filter(Boolean).join(' ') || normalized,
  } : null;
}

async function resolveTarget(ref, client) {
  const normalized = normalizeTarget(ref);
  const id = /^-?\d+$/.test(normalized) ? Number(normalized) : 0;
  const user = id < 0 ? null : await findUser(normalized);
  if (user) return user;
  const chat = await client.getChat({ chat_id: id || normalized }).catch(() => null);
  if (chat?.id) return {
    id: chat.id, username: chat.username || '', channel: ['channel', 'supergroup', 'group'].includes(chat.type),
    label: chat.title || [chat.first_name, chat.last_name].filter(Boolean).join(' ') || normalized,
  };
  return { id, username: normalized.startsWith('@') ? normalized.slice(1) : '', channel: id < 0, label: normalized };
}

function targetLink(t) {
  const title = escapeHtml(t.label);
  if (t.username && /^[\w]{3,32}$/.test(t.username)) return '<a href="https://t.me/' + t.username + '">' + title + '</a>';
  if (t.id > 0) return '<a href="tg://user?id=' + t.id + '">' + title + '</a>';
  return title;
}

function whisperCard(id, record) {
  const anon = record.mode.startsWith('anon');
  const burn = record.mode.includes('burn');
  const targetText = record.targets.map(targetLink).join(', ');
  const from = anon ? '<i>from... someone 👀</i>' : '<i>from ' + escapeHtml(record.senderName) + '</i>';
  const bottom = [
    ...(anon ? [] : [button('↩️ Whisper back', (record.senderUsername ? '@' + record.senderUsername : record.senderId) + ' ')]),
    button('✍️ New whisper', ''),
  ];
  const heading = record.burned
    ? (anon ? '🎭 <b>Burned anonymous whisper</b>' : '🔥 <b>Burned whisper</b>') + ' ➜ ' + targetText
    : modes[record.mode][2] + ' <b>' + modes[record.mode][3] + ' ➜ ' + targetText + '</b>';
  const suffix = record.burned ? '💨 <i>Read &amp; disappeared for good.</i>'
    : burn ? "💨 <i>Disappears for good once it's read.</i>" : '🔒 <i>Only ' + targetText + ' can open it.</i>';
  return {
    text: heading + '\n' + from + '\n\n' + suffix,
    reply_markup: { inline_keyboard: record.burned ? [bottom] : [
      [{ text: burn ? '🔥 Open (one-time)' : '🔒 Open whisper', callback_data: 'nminl:wh:' + id }], bottom,
    ] },
  };
}

function article(id, title, description, card) {
  return { type: 'article', id, title, description, input_message_content: {
    message_text: safeSlice(card.text, 3900), parse_mode: 'HTML', disable_web_page_preview: true,
  }, reply_markup: card.reply_markup };
}

export async function inlinePrivacyArticles(query, user, botName, client = api) {
  const flags = await kv.get('elisha:nminl_cfg_v8') || {};
  const parsed = flags.inline_whisper_pro !== false ? parseInlineWhisper(query) : null;
  if (parsed) {
    const resolved = await Promise.all(parsed.refs.map((ref) => resolveTarget(ref, client)));
    const modeOrder = Object.keys(modes);
    if (parsed.preference) modeOrder.sort((a, b) => Number(b === parsed.preference) - Number(a === parsed.preference));
    const labels = resolved.slice(0, 3).map((entry) => (entry.channel ? '📢 ' : '') + entry.label).join(', ');
    const senderName = [user.first_name, user.last_name].filter(Boolean).join(' ') || 'User';
    const cards = [];
    for (const mode of modeOrder) {
      const record = {
        mode, secret: safeSlice(parsed.secret, 4000), targets: resolved,
        senderId: user.id, senderName, senderUsername: user.username || '',
      };
      let id;
      do {
        id = Date.now().toString(36) + Math.random().toString(36).slice(2, 12);
      } while (!await kv.add(key(id), record));
      const [prefix, description] = modes[mode];
      cards.push(article('wh_' + mode + '_' + id, safeSlice(prefix + ' ➜ ' + labels, 64),
        description || '🤫 Private whisper with Whisper Back · Only ' + labels + ' can open', whisperCard(id, record)));
    }
    return { articles: cards, whisper: true };
  }
  if (flags.inline_whisper_pro !== false && targetsOnly.test(query)) {
    return { articles: [article('wh_hint_type', '✍️ Type your secret message after ' + query + '...',
      'Example: @username Hello secret! (Burn, Anonymous & Secret options appear automatically)',
      { text: '🤫 <b>Whisper Tip:</b> Type <code>@' + escapeHtml(botName) + ' @username your secret message</code>!' })] };
  }
  const name = /^(?:name|names|uname|username|sg|sangmata|nh|unh|whois|info)\s+(\S+)/i.exec(query);
  const history = /^(?:history|chathistory|chat|ch)\s+(\S+)(?:\s+(\S+))?$/i.exec(query);
  if (!name && !history) return null;
  const kind = name ? 'Name History' : 'Chat History';
  const enabled = name ? flags.inline_name_history !== false : flags.inline_chat_history !== false;
  if (!enabled) return { articles: [] };
  const ownerOnly = name ? flags.name_history_owner_only === true : flags.chat_history_owner_only !== false;
  if (ownerOnly && !await isOwner(user.id)) return { articles: [
    article((name ? 'nh' : 'ch') + '_owner_only', '🔐 ' + kind + (name ? ' is set to Owner Only' : ' is Owner Only'),
      name ? 'Owner can enable public access from /modes -> Inline & History' : 'Owner can toggle public/owner access in /modes',
      { text: name ? '🔐 Name & Username History is currently Owner-only.' : '🔐 Chat History is Owner-only.' }),
  ] };
  const ref = (name || history)[1];
  const found = await findUser(ref);
  if (!found) return { articles: [article((name ? 'nh' : 'ch') + '_not_found', "🔍 No record found for '" + ref + "'",
    'Try exact @username or numeric User ID', { text: 'No recorded ' + kind + ' found for <code>' + escapeHtml(ref) + '</code>.' })] };
  if (history) {
    // Phase 30 supplies the source archive reader. Private inbox records
    // must never be used to construct a shareable archive card.
    return { articles: [article('ch_archive_unavailable', '📜 Chat Archive', 'Recorded group history is unavailable.',
      { text: '📜 No group Chat Archive is connected.' })] };
  }
  const card = await renderNameHistoryTabs(found.id);
  return { articles: [
    article('nh_' + found.id + '_' + Math.random().toString(36).slice(2, 7),
      '🪪 Name & Username History — ' + found.label,
      'ID: ' + found.id + ' · Tap to send interactive SangMata history card', card),
  ] };
}

export async function handleInlinePrivacyCallback(cq, client = api) {
  const [prefix, action, id] = String(cq?.data || '').split(':');
  if (prefix !== 'nminl' || !['wh', 'nh', 'ch'].includes(action)) return false;
  const who = cq.from;
  if (!who?.id) return true;
  const answer = (text) => client.answerCallbackQuery({ callback_query_id: cq.id, text: safeSlice(text, 198), show_alert: true });
  const owner = await isOwner(who.id);
  if (action !== 'wh') {
    const flags = await kv.get('elisha:nminl_cfg_v8') || {};
    if ((!owner && (action === 'ch' || flags.name_history_owner_only === true))) {
      await answer(action === 'ch' ? '🔐 Chat History is Owner-only.' : '🔐 Name History is Owner-only.');
      return true;
    }
    if (action === 'ch' && (cq.inline_message_id || cq.message?.chat?.type !== 'private')) {
      await answer('📜 No group Chat Archive is connected.');
      return true;
    }
    return false;
  }
  const record = await kv.get(key(id));
  if (!record) return false;
  const username = String(who.username || '').toLowerCase();
  let allowedTarget = record.targets.some((entry) =>
    !entry.channel && (entry.id === who.id || (username && username === entry.username?.toLowerCase())));
  let channelRef;
  if (!allowedTarget) {
    for (const entry of record.targets.filter((entry) => entry.channel || entry.username)) {
      const result = await verifyWhisperChannel(client, who.id, entry, cq.message?.chat?.id)
        .catch(() => ({ authorized: false, channel: entry.channel, ref: entry.label }));
      if (result.channel) channelRef ||= result.ref;
      if (result.authorized) {
        allowedTarget = true;
        break;
      }
    }
  }
  const sender = who.id === record.senderId;
  if (!owner && !sender && !allowedTarget) {
    await answer(channelRef
      ? '📢 Channel whisper for ' + record.targets[0].label +
        '!\nOwner/Admin ho? Bot DM me bhejo:\n/linkchannel ' + channelRef + '\n(ya bot ko channel admin banao)'
      : '🔒 Only ' + record.targets[0].label + ' can open this whisper!');
    return true;
  }
  const burn = record.mode.includes('burn');
  const anon = record.mode.startsWith('anon');
  if (record.burned) {
    await answer('💨 Disappeared for good — this one-time whisper was already read.');
    return true;
  }
  if (!record.secret) {
    await answer('💨 Whisper content is empty or already burned.');
    return true;
  }
  if (burn && sender && !allowedTarget) {
    await answer('👁️ Preview (not burned yet):\n' + safeSlice(record.secret, 165));
    return true;
  }
  const burnsNow = burn && allowedTarget;
  const burned = { ...record, burned: true, secret: null };
  if (burnsNow && !(await kv.compareAndSwap(key(id), record, burned)).ok) {
    await answer('💨 Disappeared for good — this one-time whisper was already read.');
    return true;
  }
  let note = '';
  if (Array.from(record.secret).length > 185) {
    try {
      await client.sendMessage({
        chat_id: who.id, parse_mode: 'HTML', protect_content: true,
        text: (anon ? '🎭 <b>Anonymous Whisper (Full Text)</b>' : '🤫 <b>Whisper from ' + escapeHtml(record.senderName) + '</b>') +
          '\n\n<blockquote>' + escapeHtml(record.secret) + '</blockquote>',
      });
      note = '\n\n📩 Full message sent to your Bot DM!';
    } catch {
      note = '\n(Start bot DM for full text)';
    }
  }
  await answer((burnsNow ? '🔥 ' : anon ? '🎭 ' : '🤫 ') + safeSlice(record.secret, note ? 155 : burnsNow ? 190 : 192) + note);
  if (burnsNow) {
    const address = cq.inline_message_id ? { inline_message_id: cq.inline_message_id }
      : { chat_id: cq.message?.chat?.id, message_id: cq.message?.message_id };
    await client.editMessageText({ ...address, ...whisperCard(id, burned), parse_mode: 'HTML' }).catch(() => {});
  }
  return true;
}

import { api, db, kv } from 'sdk';
import { escapeHtml, isOwner, safeSlice } from './config.js';
import { groupUiCatalog } from './group_ui_catalog.js';
import { extractSettingsHtml } from './settings_customizer.js';

const categories = [
  ['quiz', '🔔 Quiz Messages'], ['moderation', '🛡️ Moderation Messages'],
  ['welcome', '👋 Welcome & Member Events'], ['leaderboard', '🏆 Leaderboard Messages'],
  ['study', '📚 Study & Announcement Messages'], ['ai', '🤖 AI & Doubt Solver Messages'],
  ['admin', '⚙️ Admin & Access Messages'], ['commands', '⌨️ Group Command Responses'],
  ['other', '📨 Other Group Messages'],
];
const labels = new Map(categories);
const catalog = categories.flatMap(([category]) => groupUiCatalog
  .filter((item) => (labels.has(item.category) ? item.category : 'other') === category)
  .map((item, index) => ({ ...item, category, sequence: index + 1 })));
const lookup = new Map(catalog.map((item) => [item.key, item]));
const pageSize = 20;
const pendingKey = (id) => 'group-ui:pending:' + id;
const searchKey = (id) => 'group-ui:search:' + id;
const button = (text, callback_data) => ({ text, callback_data });
const keyboard = (inline_keyboard) => ({ inline_keyboard });
const html = (value) => escapeHtml(value).replaceAll("'", '&#x27;');
const mediaTypes = ['photo', 'video', 'animation', 'document', 'audio', 'voice', 'sticker'];
const mediaMethod = (type) => 'send' + type[0].toUpperCase() + type.slice(1);
const privateStart = '__private_start__';

function readJson(json) {
  try { return JSON.parse(json) || {}; } catch { return {}; }
}

async function readState(key) {
  const row = await db.get('SELECT * FROM group_ui_customizations WHERE item_key = :key', { ':key': key });
  return { custom: readJson(row?.overrides), observed: readJson(row?.observed), count: row?.observed_count || 0 };
}

async function patch(key, changes) {
  await db.run(
    "INSERT INTO group_ui_customizations (item_key, overrides) VALUES (:key, json_patch('{}', :patch)) " +
    'ON CONFLICT(item_key) DO UPDATE SET overrides = json_patch(overrides, :patch)',
    { ':key': key, ':patch': JSON.stringify(changes) },
  );
}

async function reset(key) {
  await db.run("UPDATE group_ui_customizations SET overrides = '{}' WHERE item_key = :key", { ':key': key });
}

export function parseGroupUiButtons(text) {
  if (text.trim().toLowerCase() === 'none') return [];
  return text.split(/\r?\n/).filter((line) => line.trim()).map((line) => line.trim().split(' || ').map((part) => {
    const [label, target, emoji, style] = part.split(' | ').map((value) => value.trim());
    if (!label || !target) throw new Error('Use Label | https://URL or Label | callback:DATA. Separate buttons in one row with ||.');
    const result = { text: safeSlice(label, 64) };
    if (target.startsWith('callback:')) {
      let data = '';
      const encoder = new TextEncoder();
      for (const ch of target.slice(9)) {
        if (encoder.encode(data + ch).length > 64) break;
        data += ch;
      }
      if (!data) throw new Error('Button target must be https://, http:// or callback:DATA');
      result.callback_data = data;
    } else if (/^https?:\/\//i.test(target)) result.url = target;
    else throw new Error('Button target must be https://, http:// or callback:DATA');
    if (emoji) result.icon_custom_emoji_id = emoji;
    if (['primary', 'success', 'danger'].includes(style)) result.style = style;
    return result;
  }));
}

function captureTokens(template, original) {
  const parts = String(template || '').split(/\{\{(.+?)\}\}/g);
  if (parts.length < 3) return {};
  const pattern = parts.map((part, index) => index % 2 ? '(.*?)' : part.replace(/[.*+?^$(){}|[\]\\]/g, '\\$&')).join('');
  const match = new RegExp('^' + pattern + '$', 's').exec(original);
  if (!match) return {};
  return Object.fromEntries(parts.filter((_, index) => index % 2).map((key, index) => [key, match[index + 1]]));
}

export function renderGroupUiOverride(template, source, original, placeholders = {}) {
  const values = { ...captureTokens(source, original), ...placeholders, original };
  let unresolved = false;
  const output = template.replace(/\{\{(.+?)\}\}/g, (token, name) => {
    if (Object.hasOwn(values, name)) return values[name];
    unresolved = true;
    return token;
  });
  return unresolved ? null : output;
}

// Every ported send supplies its Python catalog ID. The source Python stack
// frames and their line numbers are unavailable in the isolate.
export async function sendCatalogMessage(client, key, chat, method, params, placeholders = {}) {
  const item = lookup.get(key);
  if (!item || !['group', 'supergroup'].includes(chat?.type) || chat.id !== params.chat_id) {
    return client[method](params);
  }
  const state = await readState(key).catch(() => null);
  const custom = state?.custom || {};
  let nextMethod = method;
  const next = { ...params };
  const originalField = method === 'sendMessage' || method === 'editMessageText' ? 'text' : 'caption';
  const original = params[originalField] || '';
  const entities = params.entities || params.caption_entities;
  const originalHtml = params.parse_mode === 'HTML' ? original
    : entities?.length ? extractSettingsHtml({ text: original, entities }) : html(original);
  if (custom.enabled !== false) {
    const replacement = custom.caption || custom.text;
    if (replacement && (originalField in params || mediaTypes.some((type) => method === mediaMethod(type) && type !== 'sticker'))) {
      const rendered = renderGroupUiOverride(replacement, item.default_template, originalHtml, placeholders);
      if (rendered !== null) {
        next[originalField] = rendered;
        next.parse_mode = 'HTML';
        delete next.entities;
        delete next.caption_entities;
      }
    }
    if (custom.buttons) next.reply_markup = keyboard(custom.buttons);
    if (custom.media?.id) {
      const { type, id } = custom.media;
      if (method === 'sendMessage' && type !== 'sticker') {
        next.caption = next.text;
        delete next.text;
        delete next.entities;
        delete next.disable_web_page_preview;
        delete next.link_preview_options;
        nextMethod = mediaMethod(type);
      }
      if (nextMethod === mediaMethod(type)) next[type] = id;
    }
  }
  let sent;
  try {
    sent = await client[nextMethod](next);
  } catch (error) {
    if (nextMethod === method && JSON.stringify(next) === JSON.stringify(params)) throw error;
    sent = await client[method](params);
  }
  const originalType = mediaTypes.find((type) => params[type]);
  const observed = {
    text: originalHtml, parseMode: 'HTML', buttons: params.reply_markup?.inline_keyboard || [],
    group: chat.title, mediaType: originalType, mediaId: typeof params[originalType] === 'string' ? params[originalType] : undefined,
    poll: params.options,
  };
  await db.run(
    'INSERT INTO group_ui_customizations (item_key, observed, observed_count) VALUES (:key, :data, 1) ' +
    'ON CONFLICT(item_key) DO UPDATE SET observed = :data, observed_count = observed_count + 1',
    { ':key': key, ':data': JSON.stringify(observed) },
  ).catch(() => {});
  return sent;
}

function home(command) {
  const rows = [];
  for (let i = 0; i < categories.length; i += 2) {
    rows.push(categories.slice(i, i + 2).map(([category, title]) =>
      button(title + ' · ' + catalog.filter((item) => item.category === category).length, 'egui:cat:' + category + ':0')));
  }
  rows.push([button('💌 Private DM · /start Welcome', 'egui:dmhome')], [button('🔎 Search all group messages', 'egui:search')]);
  const title = '<b>🌸 ELISHA · GROUP UI</b>\n\n';
  return {
    text: title + (command
      ? 'Browse every catalogued group message by section, or use Global Search to find any item.\n' +
        'Open an item to preview, edit text, buttons, media, enable/disable or reset it.\n' +
        'Each list page shows 20 items.\n\nAvailable group messages: <b>' + catalog.length + '</b>'
      : 'Browse all group messages or use Global Search:'),
    reply_markup: keyboard(rows),
  };
}

async function renderList(category, page, search = '') {
  const rows = await db.all('SELECT item_key, overrides, observed FROM group_ui_customizations');
  const states = new Map(rows.map((row) => [row.item_key, { custom: readJson(row.overrides), observed: readJson(row.observed) }]));
  const terms = search.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const items = catalog.filter((item) => {
    if (category !== 'search') return item.category === category;
    const haystack = JSON.stringify([item, states.get(item.key)]).toLowerCase();
    return terms.length && terms.every((term) => haystack.includes(term));
  });
  if (!items.length && category !== 'search') return {
    text: '<b>' + html(labels.get(category) || category) + '</b>\n\n' +
      'No source-defined group message was found in this section.\n' +
      'Runtime-observed group notifications will appear here when sent.\n\n' +
      'Past Telegram group history cannot be fetched by the Bot API.',
    reply_markup: keyboard([[button('⬅️ Sections', 'egui:home')]]),
  };
  const navigation = [];
  const prefix = category === 'search' ? 'egui:searchpage:' : 'egui:cat:' + category + ':';
  if (page > 0) navigation.push(button('⬅️ Previous', prefix + (page - 1)));
  if ((page + 1) * pageSize < items.length) navigation.push(button('Next ➡️', prefix + (page + 1)));
  const buttons = items.slice(page * pageSize, (page + 1) * pageSize).map((item) => [
    button(String(item.sequence).padStart(3, '0') + ' · ' +
      (states.get(item.key)?.custom.enabled === false ? '⚫ ' : '🟢 ') + safeSlice(item.displayTitle, 42),
    'egui:item:' + item.key + ':' + category),
  ]);
  if (navigation.length) buttons.push(navigation);
  buttons.push([button('🔎 Search messages', 'egui:search')], [
    category === 'search' ? button('⬅️ Search home', 'egui:searchhome') : button('⬅️ Group UI sections', 'egui:home'),
  ]);
  return {
    text: category === 'search'
      ? '<b>🔎 Search results</b> · ' + items.length + ' match(es)\nQuery: <code>' + html(search) + '</code>'
      : '<b>' + html(labels.get(category)) + '</b>\nMeaningful titles · ' + items.length + ' group message(s) · 20 per page',
    reply_markup: keyboard(buttons),
  };
}

function availableMedia(item) {
  return /^(?:send|reply)_(?:message|text|html|markdown|markdown_v2|photo|video|animation|document|audio|voice|sticker)$/.test(item.method);
}

function previewText(item, state) {
  const template = item.default_template === '{{original}}' ? '' : item.default_template;
  return state.custom.text || state.custom.caption || state.observed.text || template || '';
}

function screen(item, state, suffix = '') {
  const { custom, observed, count } = state;
  const action = (text, name) => button(text, 'egui:act:' + item.key + ':' + name);
  const media = custom.media?.type || observed.mediaType;
  const buttons = custom.buttons || observed.buttons || [];
  return {
    text: '<b>' + String(item.sequence).padStart(3, '0') + ' · ' + html(item.displayTitle) + '</b>\n' +
      'Section: ' + html(labels.get(item.category)) + '\nStatus: ' + (custom.enabled === false ? 'Disabled' : 'Enabled') +
      '\nGroup: ' + html(observed.group || 'Observed group') + '\nSeen: ' + count + ' times\nSource: ' +
      html(item.file) + ':' + item.line + ' · ' + html(item.method) + '\nButtons: ' +
      (observed.buttons ? buttons.flat().length : 'captured on next group send') + ' · Media: ' +
      html(media || 'captured on next group send') + '\n\n<b>Current message preview:</b>\n' +
      (safeSlice(previewText(item, state), 1800) || '<i>Exact Telegram message will appear after this call-site is next used in a group. The source template is dynamic and is not replaced with invented text.</i>') + suffix,
    reply_markup: keyboard([
      [action('👁 Full Preview', 'preview')],
      [action('✏️ Edit Text', 'text'), action('🔘 Edit Buttons', 'buttons')],
      [...(availableMedia(item) ? [action('🖼 Edit Media', 'media')] : []), action('🟢/⚫ Enable', 'toggle')],
      [action('♻️ Reset to Current Default', 'reset')],
      [button('⬅️ Back to list', 'egui:cat:' + item.category + ':0')],
    ]),
  };
}

export async function getPrivateStartUi() {
  return (await readState(privateStart)).custom;
}

export async function handleGroupUiCommand(msg, command) {
  if (!['ui', 'uicancel'].includes(command)) return false;
  if (msg.chat?.type !== 'private' || !await isOwner(msg.from?.id)) return true;
  await kv.delete(pendingKey(msg.from.id));
  const view = command === 'ui' ? home(true) : { text: 'Cancelled. Use /UI to continue.' };
  await api.sendMessage({ chat_id: msg.chat.id, ...view, parse_mode: 'HTML', reply_parameters: { message_id: msg.message_id } });
  return true;
}

export async function handleGroupUiCallback(cq) {
  if (!cq.data?.startsWith('egui:') || /^egui:-?\d+:/.test(cq.data)) return false;
  const uid = cq.from?.id;
  const chat = cq.message?.chat;
  if (chat?.type !== 'private' || !await isOwner(uid)) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner-only control', show_alert: true });
    return true;
  }
  await api.answerCallbackQuery({ callback_query_id: cq.id });
  const edit = (view) => api.editMessageText({ chat_id: chat.id, message_id: cq.message.message_id, parse_mode: 'HTML', ...view });
  const send = (text, more) => api.sendMessage({ chat_id: chat.id, text, ...more });
  const [, type, key, action] = cq.data.split(':');
  try {
    if (type === 'home' || type === 'searchhome') await edit(home(false));
    if (type === 'cat') await edit(await renderList(key, Math.max(0, Number(action) || 0)));
    if (type === 'searchpage') await edit(await renderList('search', Math.max(0, Number(key) || 0), await kv.get(searchKey(uid)) || ''));
    if (type === 'search') {
      await kv.set(pendingKey(uid), { action: 'search' });
      await send('🔎 Send a title, keyword, command, source filename or message text to search across all /UI items. Send /uicancel to cancel.');
    }
    if (type === 'dmhome') {
      const config = await getPrivateStartUi();
      await edit({
        text: '<b>💌 PRIVATE DM · /START WELCOME</b>\\n\\nEdit the private welcome message and its three buttons.\\n\\n<b>Current text:</b>\\n<pre>' +
          safeSlice(html(config.text || '(Using built-in default)'), 2500) + '</pre>',
        reply_markup: keyboard([
          [button('✏️ Edit Welcome Text', 'egui:dmtext')], [button('🔘 Edit Buttons', 'egui:dmbuttons')],
          [button('♻️ Reset Defaults', 'egui:dmreset')], [button('⬅️ UI Home', 'egui:home')],
        ]),
      });
    }
    if (type === 'dmreset') {
      await reset(privateStart);
      await edit({ text: '✅ Private /start welcome reset to built-in defaults.', reply_markup: keyboard([[button('⬅️ Private DM Editor', 'egui:dmhome')]]) });
    }
    if (type === 'dmtext' || type === 'dmbuttons') {
      await kv.set(pendingKey(uid), { action: type });
      await send((type === 'dmtext'
        ? 'Send the new /start welcome text. HTML-style formatting is not required; plain text is saved.\\n'
        : 'Send buttons using one button per line; use || for buttons in the same row.\\nFormat: Label | https://URL or Label | callback:DATA\\nDefault callback buttons: start_help_commands and contact_owner.\\n') + 'Send /uicancel to cancel.');
    }
    if (type !== 'item' && type !== 'act') return true;
    const item = lookup.get(key);
    if (!item) {
      if (type === 'item') await edit({ text: 'This group message is no longer in the live catalogue. Use /UI again.' });
      else await send('Group message not found.');
      return true;
    }
    const state = await readState(key);
    if (type === 'item') await edit(screen(item, state));
    if (action === 'toggle' && type === 'act') {
      await patch(key, { enabled: state.custom.enabled === false });
      await edit(screen(item, await readState(key)));
    }
    if (action === 'reset' && type === 'act') {
      await reset(key);
      await edit(screen(item, await readState(key), '\n\n<i>Custom edits removed. Current live group defaults restored.</i>'));
    }
    if (action === 'preview' && type === 'act') {
      const text = previewText(item, state);
      const media = state.custom.media || { id: state.observed.mediaId, type: state.observed.mediaType };
      const sourceButtons = state.custom.buttons || state.observed.buttons || [];
      const previewButtons = sourceButtons.map((row) => row.filter((entry) => entry.url)).filter((row) => row.length);
      const markup = previewButtons.length ? keyboard(previewButtons) : undefined;
      if (media.id && mediaTypes.includes(media.type)) {
        const caption = media.type === 'sticker' ? {} : { caption: safeSlice(text, 1024), parse_mode: 'HTML' };
        await api[mediaMethod(media.type)]({ chat_id: chat.id, [media.type]: media.id, ...caption, reply_markup: markup });
      }
      if (text && (!media.id || media.type === 'sticker' || text.length > 1024)) {
        for (const chunk of Array.from(text).join('').match(/[\s\S]{1,3900}/gu) || []) {
          await send(chunk, { parse_mode: 'HTML', reply_markup: markup }).catch(() => send(safeSlice(chunk, 3900)));
        }
      }
      if (!text && !media.id) await send('Exact Telegram message will appear after this call-site is next used in a group.');
    }
    if (type === 'act' && ['text', 'buttons', 'media'].includes(action)) {
      if (action === 'media' && !availableMedia(item)) return true;
      await kv.set(pendingKey(uid), { action, key });
      if (action === 'text') {
        const names = Object.keys(item.placeholder_help || {});
        await send('Send the replacement text with formatting/Premium Emoji.\n' +
          'For dynamic content, use {{original}} to retain the live generated message.' +
          (names.length ? '\n\nDynamic placeholders: ' + names.map((name) => '{{' + name + '}}').join(', ') : '') +
          '\nSend /uicancel to cancel.');
      } else if (action === 'buttons') {
        const current = (state.custom.buttons || state.observed.buttons || []).map((row) =>
          row.map((entry) => [entry.text, entry.url || 'callback:' + entry.callback_data, entry.icon_custom_emoji_id, entry.style]
            .filter((part, index) => part || index < 2).join(' | ')).join(' || ')).join('\n');
        await send('Edit current group buttons. Each line is one row; use || for multiple buttons in the same row.\n' +
          'Format: <code>Label | URL-or-callback:DATA | optional_custom_emoji_id | optional_style</code>\n' +
          'Example: <code>Open | https://example.com</code>\nSend <code>none</code> to remove buttons.\n\n' +
          'Current layout:\n<pre>' + html(current || 'No buttons captured') + '</pre>\nSend /uicancel to cancel.', { parse_mode: 'HTML' });
      } else {
        await send('Send photo, video, GIF/animation, document, audio, voice or sticker with an optional caption. Send /uicancel to cancel.');
      }
    }
  } catch {
    await send('Group UI action failed. Check ELISHA logs.').catch(() => {});
  }
  return true;
}

export async function consumeGroupUiInput(msg) {
  if (msg.chat?.type !== 'private' || !await isOwner(msg.from?.id)) return false;
  const uid = msg.from.id;
  const pending = await kv.get(pendingKey(uid));
  if (!pending) return false;
  const send = (text, more) => api.sendMessage({ chat_id: msg.chat.id, text, ...more, reply_parameters: { message_id: msg.message_id } });
  const raw = msg.text?.trim() || '';
  if (raw.startsWith('/')) {
    await kv.delete(pendingKey(uid));
    if (!/^\/(?:ui)?cancel$/i.test(raw)) return false;
    await send('Cancelled. Use /UI to continue.');
    return true;
  }
  const { action, key } = pending;
  if (action === 'search') {
    if (!raw) await send('Please send a word or phrase to search. Send /uicancel to cancel.');
    else {
      const query = safeSlice(raw, 100);
      await kv.delete(pendingKey(uid));
      await kv.set(searchKey(uid), query);
      const view = await renderList('search', 0, query);
      if (view.text.startsWith('<b>🔎 Search results</b> · 0 ')) {
        await send('No group UI messages found for: ' + html(query), { parse_mode: 'HTML', reply_markup: keyboard([
          [button('🔎 Search again', 'egui:search'), button('⬅️ UI home', 'egui:home')],
        ]) });
      } else await send(view.text, { reply_markup: view.reply_markup, parse_mode: 'HTML' });
    }
    return true;
  }
  if (action === 'dmtext' || action === 'dmbuttons') {
    if (!msg.text) await send(action === 'dmtext' ? 'Please send welcome text.' : 'Please send button layout as text.');
    else {
      let changes;
      try { changes = action === 'dmtext' ? { text: msg.text } : { buttons: parseGroupUiButtons(msg.text) }; }
      catch (error) { await send('Button format error: ' + error.message); return true; }
      await patch(privateStart, changes);
      await kv.delete(pendingKey(uid));
      await send('✅ Private /start UI saved. It will apply to future /start messages.');
    }
    return true;
  }
  if (!lookup.has(key)) {
    await kv.delete(pendingKey(uid));
    await send('Group UI item not found. Use /UI again.');
    return true;
  }
  let changes, suffix = '';
  if (action === 'text') {
    if (msg.text == null) {
      await send('Please send a text message. Premium custom emoji can be included in that message.');
      return true;
    }
    changes = { text: msg.entities?.length ? extractSettingsHtml(msg) : html(msg.text), caption: null, media: null };
    const count = (msg.entities || []).filter((entity) => entity.type === 'custom_emoji').length;
    if (count) suffix = '\nPremium Emoji entities preserved: ' + count + '.';
  } else if (action === 'buttons') {
    try { changes = { buttons: parseGroupUiButtons(msg.text || '') }; }
    catch (error) { await send(error.message); return true; }
    suffix = '\nOriginal row layout has been replaced by the supplied layout.';
  } else if (action === 'media') {
    const type = mediaTypes.find((candidate) => candidate === 'photo' ? msg.photo?.length : msg[candidate]?.file_id);
    if (!type) {
      await send('Unsupported media. Send photo, video, animation, document, audio, voice or sticker.');
      return true;
    }
    const { observed } = await readState(key);
    if (observed.mediaType && type !== observed.mediaType) {
      await send('This group notification currently uses ' + observed.mediaType + '. Send the same media type so Telegram can replace it safely.');
      return true;
    }
    if (!observed.mediaType && type === 'sticker') {
      await send('A text notification can be converted to photo/video/animation/document/audio/voice, but not sticker because stickers cannot carry its text.');
      return true;
    }
    const id = type === 'photo' ? msg.photo.at(-1).file_id : msg[type].file_id;
    const caption = msg.caption_entities?.length
      ? extractSettingsHtml({ text: msg.caption, entities: msg.caption_entities }) : html(msg.caption || '');
    changes = { media: { type, id }, caption: caption || null };
    suffix = '\nMedia saved: ' + type + '.';
  }
  if (!changes) await send('Unknown edit action. Use /UI again.');
  else {
    try {
      await patch(key, changes);
      await send('Saved successfully.\nThis change applies only to this group notification.\nUse Preview to inspect it or /UI to continue.' + suffix);
    } catch {
      await send('Could not save this change. Check ELISHA logs.');
      return true;
    }
  }
  await kv.delete(pendingKey(uid));
  return true;
}

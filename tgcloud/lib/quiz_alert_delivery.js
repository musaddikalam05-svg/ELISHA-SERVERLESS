import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { escapeHtml, getIstParts, safeSlice } from './config.js';
import { sendCatalogMessage } from './group_ui.js';
import { buildMarkupFromButtons, getSlotOverride } from './easy_buttons.js';

const offset = 330 * 60_000;
const smart = [[60, 45, 'scheduled'], [30, 15, 'hour'], [10, 10, 'countdown']];
const presets = {
  smart,
  hourly: [[60, 60, 'scheduled'], [30, 30, 'hour'], [10, 15, 'countdown']],
  fast: [[45, 30, 'scheduled'], [15, 15, 'countdown']],
  minimal: [[60, 120, 'scheduled'], [10, 30, 'countdown']],
};
const icons = [
  ['physical chemistry', '⚗️'], ['organic chemistry', '🧪'], ['chemistry', '🧪'],
  ['physics', '⚛️'], ['botany', '🌿'], ['zoology', '🧬'], ['biology', '🌿'],
  ['mathematics', '📐'], ['maths', '📐'], ['mixed', '📚'],
];

function rounded(value) {
  const whole = Math.floor(value);
  return value - whole === 0.5 ? whole + whole % 2 : Math.round(value);
}

export function alertCadence(seconds, mode = 'smart', customInterval = 45) {
  const minutes = seconds / 60;
  const interval = Math.max(5, Math.min(240, Number(customInterval) || 45));
  const steps = mode === 'custom'
    ? [[Math.max(15, interval), interval, 'scheduled'], [10, Math.min(interval, 10), 'countdown']]
    : (Object.hasOwn(presets, mode) ? presets[mode] : smart);
  const labels = {
    scheduled: 'Scheduled Reminder',
    hour: minutes >= 52 ? '1-Hour Countdown' : rounded(minutes) + '-Min Reminder',
    countdown: rounded(minutes) + '-Min Countdown',
  };
  const step = steps.find(([minimum]) => minutes > minimum);
  if (step) return { seconds: step[1] * 60, label: labels[step[2]] };
  if (minutes > 4) return { seconds: 300, label: Math.max(5, rounded(minutes)) + '-Min Final Call' };
  return { seconds: 120, label: 'Starting Very Soon' };
}

export function istTimestamp(day, clock) {
  if (!/^\d{2}:\d{2}$/.test(clock) || Number(clock.slice(0, 2)) > 23 || Number(clock.slice(3)) > 59) return NaN;
  return Date.parse(day + 'T' + clock + ':00+05:30');
}

export function alertDue(now, due, group, prior) {
  const remaining = (due - now) / 1000;
  if (remaining <= 45 || !Number.isFinite(remaining)) return null;
  const day = getIstParts(new Date(now)).dayKey;
  const dueDay = getIstParts(new Date(due)).dayKey;
  if (day < dueDay && remaining > 7200) return null;
  const configured = istTimestamp(day, group.alert_start_time_ist || '08:00');
  const starts = Number.isFinite(configured) ? configured : istTimestamp(day, '08:00');
  if (day === dueDay && due > starts && now < starts) return null;
  const cadence = alertCadence(remaining, String(group.alert_cadence_mode || 'smart').toLowerCase(), group.alert_interval_minutes);
  const dedup = Math.max(75, Math.trunc(alertCadence(remaining).seconds * 0.85));
  if (prior?.due === due && now - prior.sentAt < Math.max(60, cadence.seconds - 20, dedup) * 1000) return null;
  return cadence.label;
}

const escape = (value) => escapeHtml(value).replaceAll("'", '&#x27;');
const localTime = new Intl.DateTimeFormat('en-US', {
  timeZone: 'Asia/Kolkata', hour: 'numeric', minute: '2-digit', hour12: true,
});
const weekday = new Intl.DateTimeFormat('en-US', { timeZone: 'Asia/Kolkata', weekday: 'long' });
const shortDate = new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Kolkata', day: '2-digit', month: 'short' });
const fallbackMotivation = 'Switch gears smoothly across subjects — calm focus and smart elimination win the quiz!';

function splitSubjects(items) {
  const groups = new Map();
  for (const item of items) {
    const subject = String(item.subject || '').trim() || 'Mixed';
    const chapter = String(item.chapter || '').trim() || 'Chapter';
    if (!groups.has(subject)) groups.set(subject, new Set());
    groups.get(subject).add(chapter);
  }
  return groups;
}

export function buildQuizAlert(group, items, now, due, kind) {
  const pairs = splitSubjects(items);
  const chapterCount = [...pairs.values()].reduce((sum, chapters) => sum + chapters.size, 0);
  const section = [...pairs].map(([subject, chapters]) => {
    const icon = icons.find(([name]) => subject.toLowerCase().includes(name))?.[1] || '📘';
    return icon + ' <b>' + escape(subject.toUpperCase()) + '</b>\n<blockquote expandable>' +
      [...chapters].map((chapter, i) => (i + 1) + '. ' + escape(chapter)).join('\n') + '</blockquote>';
  }).join('\n\n');
  const title = safeSlice((group.title_template || '{DAY} QUIZ • {DATE}').trim()
    .replaceAll('{DAY}', weekday.format(due)).replaceAll('{DATE}', shortDate.format(due))
    .replaceAll('{SUBJECT}', () => [...pairs.keys()].join(' + ')).trim(), 120);
  const chat = String(group.group_title || group.chat_id).trim();
  const time = localTime.format(due);
  const minutes = Math.floor((due - now) / 60_000);
  const hours = Math.floor(minutes / 60);
  const extra = minutes % 60;
  const eta = due - now <= 60_000 ? 'STARTING NOW'
    : hours > 0 ? 'IN ' + hours + 'H' + (extra ? ' ' + extra + 'M' : '') : 'IN ' + minutes + ' MIN';
  const questions = Number(group.question_count || 10);
  const seconds = Number(group.seconds_per_question || 30);
  const head = /^(✨|🏆|👑|🌟|💎|🔥)/u.test(chat) ? '' : '✨ ';
  const text = [
    '🔔 <b>Q U I Z   A L E R T</b> 🔔  •  <i>' + escape(kind) + '</i>',
    head + '<b>' + escape(chat) + '</b>', '━━━━━━━━━━━━━━━━━━━━', '',
    '<blockquote>⚜️ <i>Crafted with dedication, shared for a greater purpose.</i>\n— <b>𓆩𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴𓆪</b></blockquote>',
    '', '📖 <b>' + escape(title) + '</b>', '',
    '📚 <b>SUBJECTS &amp; CHAPTERS</b>  <i>(' + pairs.size + ' ' + (pairs.size === 1 ? 'Subject' : 'Subjects') +
      ' • ' + chapterCount + ' ' + (chapterCount === 1 ? 'Chapter' : 'Chapters') + ')</i>',
    '', section, '',
    '📝 <b>' + questions + ' Questions</b>   •   ⏱️ <b>' + seconds + 's / Q</b>   •   ⌛ <b>~' +
      Math.max(1, rounded(questions * seconds / 60)) + ' min</b>', '',
    '<blockquote>🕐 <b>STARTS AT ' + time + ' IST SHARP</b>  (' + eta + ')</blockquote>', '',
    '✨ <i>' + fallbackMotivation + '</i>',
    '🚀 <b>Read carefully and give every question your best shot!</b>',
  ].join('\n');
  return { text, placeholders: {
    group_title: escape(chat), title: escape(title), subject_chapter_text: section,
    total_questions: String(questions), seconds_per_question: String(seconds), scheduled_text: time,
  } };
}

function stateKey(chatId) {
  return 'quiz-alert-state:' + chatId;
}

async function deleteAlerts(chatId, ids, client) {
  const failed = [];
  for (const id of new Set(ids.filter((value) => Number(value) > 0))) {
    try {
      if (await client.deleteMessage({ chat_id: chatId, message_id: Number(id) }) === false) failed.push(id);
    } catch (error) {
      if (!/message to delete not found/i.test(String(error?.message))) failed.push(id);
    }
  }
  return failed;
}

async function alertThread(group) {
  if (group.thread_id) return Number(group.thread_id);
  const row = await db.get('SELECT quiz_thread_id FROM groups WHERE id = :id', { ':id': group.chat_id }).catch(() => null);
  return row?.quiz_thread_id || ({ '-1003960855529': 24104, '-1004424008724': 19 })[group.chat_id] || 0;
}

function legacyIds(group) {
  if (group.last_alert_chat_id && Number(group.last_alert_chat_id) !== Number(group.chat_id)) return [];
  return [group.last_alert_message_id, ...(group.alert_message_ids || [])].map(Number).filter((id) => id > 0);
}

async function withAlertState(group, operation) {
  const key = stateKey(group.chat_id);
  if (!await kv.add(key + ':lease', true, { ttl: 60 })) return false;
  try {
    const stored = await kv.get(key) || {};
    const topic = String(await alertThread(group));
    const topics = stored.topics || { [topic]: stored };
    return await operation(topics, topic, (data) => kv.set(key, { topics: data }));
  } finally {
    await kv.delete(key + ':lease');
  }
}

async function postAlert(group, items, now, due, title, threadId, kind, client, catalogKey, messageId, caption) {
  const { text, placeholders } = buildQuizAlert({ ...group, group_title: title }, items, now, due, kind);
  const chat = { id: group.chat_id, type: 'supergroup', title };
  const slot = await getSlotOverride(group.chat_id, 'quiz_alert_card').catch(() => null);
  let buttons;
  try { buttons = JSON.parse(slot?.buttonsJson || '[]'); } catch { buttons = []; }
  const replyMarkup = buildMarkupFromButtons(buttons, 'quiz_alert_card', group.chat_id);
  const options = {
    chat_id: group.chat_id, parse_mode: 'HTML',
    ...(replyMarkup ? { reply_markup: replyMarkup } : {}),
  };
  if (messageId) {
    const address = { ...options, message_id: messageId };
    return sendCatalogMessage(client, catalogKey, chat, caption ? 'editMessageCaption' : 'editMessageText',
      caption ? { ...address, caption: safeSlice(text, 1024) }
        : { ...address, text, disable_web_page_preview: true }, placeholders);
  }
  return sendCatalogMessage(client, catalogKey, chat, 'sendMessage', {
    ...options, text, disable_web_page_preview: true,
    ...(threadId ? { message_thread_id: threadId } : {}),
  }, placeholders);
}

async function cleanupStartedQuiz(group, client, topics, save, due) {
  if (group.alert_delete_on_start === false) return;
  const previous = topics.cleanup;
  if (previous?.due === due) {
    if (previous.ids?.length) {
      const failed = await deleteAlerts(group.chat_id, previous.ids, client);
      await save({ ...topics, cleanup: { ...previous, ids: failed } });
    }
    return;
  }
  const runs = await db.all(
    "SELECT r.id, r.alert_message_id FROM quiz_runs r JOIN quizzes q ON q.id = r.quiz_id " +
    "WHERE COALESCE(r.target_chat_id, q.target_chat_id) = :chat AND r.alert_message_id > 0 " +
    "AND LOWER(r.status) IN ('scheduled', 'pending', 'running')",
    { ':chat': group.chat_id },
  ).catch(() => []);
  const tracked = Object.values(topics).flatMap((entry) => entry.ids || []);
  const legacyImported = Object.values(topics).some((entry) => entry.importedLegacy);
  const ids = [...new Set([...tracked, ...(!legacyImported ? legacyIds(group) : []), ...runs.map((run) => run.alert_message_id)])];
  if (!ids.length) {
    await save({ ...topics, cleanup: { due, importedLegacy: true, ids: [] } });
    return;
  }
  const failed = await deleteAlerts(group.chat_id, ids, client);
  const next = Object.fromEntries(Object.entries(topics).map(([thread, entry]) => [
    thread, { ...entry, importedLegacy: true, ids: (entry.ids || []).filter((id) => failed.includes(id)), messageId: null },
  ]));
  next.cleanup = { due, importedLegacy: true, ids: failed };
  await save(next);
  for (const { id, alert_message_id } of runs) {
    if (!failed.includes(alert_message_id)) {
      await db.run('UPDATE quiz_runs SET alert_message_id = NULL WHERE id = :id AND alert_message_id = :mid',
        { ':id': id, ':mid': alert_message_id });
    }
  }
}

async function resolveAlertGroup(group, client) {
  const live = await client.getChat({ chat_id: group.chat_id }).catch(() => null);
  return live?.title || group.group_title;
}

function sentAsMedia(message) {
  return ['photo', 'video', 'animation', 'document', 'audio', 'voice'].some((kind) => Boolean(message?.[kind]));
}

export async function tickAutoQuizAlert(group, items, now, due, client = api, catalogKey = 'group_autoquiz_alert_v1') {
  if (!group.chat_id || group.alerts_enabled === false || !items.length || !Number.isFinite(due)) return false;
  return withAlertState(group, async (topics, topic, save) => {
    if (now >= due) {
      await cleanupStartedQuiz(group, client, topics, save, due);
      return false;
    }
    const prior = topics[topic] || {};
    const kind = alertDue(now, due, group, prior);
    if (!kind) return false;
    const old = [...(prior.ids || []), ...(!Object.values(topics).some((entry) => entry.importedLegacy) ? legacyIds(group) : [])];
    if (group.last_alert_message_id && !prior.importedLegacy && legacyIds(group).includes(Number(group.last_alert_message_id))) {
      old.push(Number(group.last_alert_message_id));
    }
    const failed = await deleteAlerts(group.chat_id, old, client);
    await save({ ...topics, [topic]: { ...prior, importedLegacy: true, ids: failed, messageId: null } });
    const title = await resolveAlertGroup(group, client);
    const sent = await postAlert(group, items, now, due, title, Number(topic), kind, client, catalogKey);
    if (!sent?.message_id) return false;
    await save({ ...topics, [topic]: {
      due, sentAt: now, importedLegacy: true, ids: [...failed, sent.message_id],
      messageId: sent.message_id, caption: sentAsMedia(sent),
    } });
    return true;
  });
}

export async function refreshAutoQuizAlert(group, items, now, due, { client = api, sendIfMissing = false } = {}) {
  if (!group.chat_id || !items.length || !Number.isFinite(due)) return false;
  return withAlertState(group, async (topics, topic, save) => {
    const prior = topics[topic] || {};
    const catalogKey = 'group_autoquiz_alert_v1';
    const messageId = prior.messageId || prior.ids?.at(-1) ||
      (!Object.values(topics).some((entry) => entry.importedLegacy) ? legacyIds(group)[0] : null);
    const allowSend = sendIfMissing && group.enabled && group.alerts_enabled !== false && due > now;
    if (!messageId && !allowSend) return false;
    const title = await resolveAlertGroup(group, client);
    if (messageId) {
      try {
        await postAlert(group, items, now, due, title, Number(topic), 'Live Updated', client, catalogKey, messageId, prior.caption);
        await save({ ...topics, [topic]: {
          ...prior, due, sentAt: prior.sentAt || now, messageId, ids: [...new Set([...(prior.ids || []), messageId])],
        } });
        return true;
      } catch (error) {
        if (/message is not modified/i.test(String(error.message))) return true;
        if (!/message to edit not found|message (?:can't|cannot) be edited/i.test(String(error.message))) throw error;
      }
    }
    if (!allowSend) return false;
    const sent = await postAlert(group, items, now, due, title, Number(topic), 'Live Updated', client, catalogKey);
    if (!sent?.message_id) return false;
    await save({ ...topics, [topic]: {
      ...prior, due, sentAt: now, messageId: sent.message_id, caption: sentAsMedia(sent),
      ids: [...new Set([...(prior.ids || []), sent.message_id])], importedLegacy: true,
    } });
    return true;
  });
}

export function quizTimeToday(group, now) {
  const shifted = new Date(now + offset);
  return {
    due: istTimestamp(shifted.toISOString().slice(0, 10), group.time_ist || '20:00'),
    weekdayIndex: shifted.getUTCDay(),
  };
}

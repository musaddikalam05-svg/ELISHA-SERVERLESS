import { kv } from 'sdk';
import { api } from './tg_api.js';
import { escapeHtml, isOwner } from './config.js';
import { loadAutoQuizConfig, saveAutoQuizConfig } from './autoquiz_daily.js';

const cadenceNames = {
  smart: 'Smart AI (45m → 15m → 10m → 5m → 2m)',
  hourly: 'Hourly (60m → 30m → 15m → 5m → 2m)',
  fast: 'Frequent (30m → 15m → 5m → 2m)',
  minimal: 'Minimal (120m → 30m → 5m)',
  custom: 'Custom Interval',
};
const pendingKey = (id) => 'autoquiz-alert-input:' + id;
const button = (text, callback_data) => ({ text, callback_data });
const cancel = { inline_keyboard: [[button('🔙 Cancel', 'aq:alert_cfg')]] };

export function parseAlertTime(raw) {
  const match = /^(\d{1,2})(?::(\d{2}))?\s*(AM|PM)?$/i.exec(String(raw || '').trim());
  if (!match) return null;
  let hour = Number(match[1]);
  const minutes = Number(match[2] || 0);
  const period = match[3]?.toUpperCase();
  if (minutes > 59 || (period ? hour < 1 || hour > 12 : hour > 23)) return null;
  if (period) hour = hour % 12 + (period === 'PM' ? 12 : 0);
  return String(hour).padStart(2, '0') + ':' + String(minutes).padStart(2, '0');
}

function formatTime(time = '08:00') {
  const match = parseAlertTime(time);
  if (!match) return '8:00 AM';
  const [hour, minutes] = match.split(':');
  return (Number(hour) % 12 || 12) + ':' + minutes + (Number(hour) < 12 ? ' AM' : ' PM');
}

export function renderAlertTiming(group, note = '') {
  const start = group.alert_start_time_ist || '08:00';
  const mode = group.alert_cadence_mode || 'smart';
  const interval = group.alert_interval_minutes || 45;
  const deleteOnStart = group.alert_delete_on_start !== false;
  const cadence = mode === 'custom' ? 'Custom (Every ' + interval + ' min → 5m → 2m)' : cadenceNames[mode] || cadenceNames.smart;
  const timeButton = (time) => button((time === start ? '✅ ' : '') + formatTime(time), 'aq:alstart:' + time);
  const cadenceButton = (key, label) => button((key === mode ? '✅ ' : '') + label, 'aq:alcad:' + key);
  return {
    text: [
      '⏰ <b>QUIZ ALERT TIMING &amp; AUTO-DELETE</b>',
      '👥 <b>Group:</b> ' + escapeHtml(group.group_title || group.chat_id),
      '━━━━━━━━━━━━━━━━━━━━',
      '🌅 <b>1st Alert Start Time:</b> <b>' + formatTime(start) + ' IST</b>',
      '🏁 <b>Alerts Run Until:</b> Quiz Start (<b>' + formatTime(group.time_ist || '20:00') + ' IST</b>)',
      '🔁 <b>Reminder Cadence:</b> <b>' + escapeHtml(cadence) + '</b>',
      '🧹 <b>Delete ALL Alerts on Quiz Start:</b> ' + (deleteOnStart ? '🟢 ON' : '🔴 OFF'),
      '',
      '<i>Pick a start time &amp; cadence preset below, or tap Custom to enter your own exact time/interval.</i>',
      ...(note ? ['', '✅ <i>' + escapeHtml(note) + '</i>'] : []),
    ].join('\n'),
    reply_markup: { inline_keyboard: [
      ['07:00', '08:00', '09:00'].map(timeButton),
      [timeButton('10:00'), timeButton('12:00'), button('⌨️ Custom Start Time', 'aq:alstart_custom')],
      [cadenceButton('smart', 'Smart (45m→2m)'), cadenceButton('hourly', 'Hourly (60m→2m)')],
      [cadenceButton('fast', 'Fast (30m→2m)'), cadenceButton('minimal', 'Minimal (120m→5m)')],
      [button('⌨️ Custom Interval (' + interval + 'm)', 'aq:alint_custom')],
      [button('🧹 Delete All Alerts on Quiz Start: ' + (deleteOnStart ? 'ON' : 'OFF'), 'aq:aldel_toggle')],
      [button('🔙 Back to Advanced Settings', 'aq:adv')],
    ] },
  };
}

export async function handleAlertTimingCallback(cq) {
  const [, action, ...args] = String(cq?.data || '').split(':');
  if (!cq?.data?.startsWith('aq:') || !['alert_cfg', 'alstart', 'alstart_custom', 'alcad', 'alint_custom', 'aldel_toggle'].includes(action)) return false;
  const owner = await isOwner(cq.from?.id);
  await api.answerCallbackQuery({ callback_query_id: cq.id, ...(owner ? {} : { text: 'Owner only.', show_alert: true }) });
  if (!owner || !cq.message?.chat?.id) return true;
  const root = await loadAutoQuizConfig();
  const key = root.active_group_id || Object.keys(root.groups)[0];
  const group = root.groups[key];
  if (!group) return true;
  const edit = (view) => api.editMessageText({
    chat_id: cq.message.chat.id, message_id: cq.message.message_id, parse_mode: 'HTML', ...view,
  });
  if (action === 'alstart_custom' || action === 'alint_custom') {
    const time = action === 'alstart_custom';
    await kv.set(pendingKey(cq.from.id), { key, time });
    await edit({
      text: time ? '🌅 <b>SET CUSTOM 1ST ALERT START TIME</b>\n━━━━━━━━━━━━━━━━━━━━\n' +
        'Send the time (IST) when quiz alerts should begin each day.\n\n' +
        'Examples: <code>8:00 AM</code>, <code>7:30 AM</code>, <code>09:15</code>, <code>1:00 PM</code>\n' +
        'Send <code>cancel</code> to go back.'
        : '🔁 <b>SET CUSTOM ALERT REPEAT INTERVAL</b>\n━━━━━━━━━━━━━━━━━━━━\n' +
        'Enter how often alerts should repeat (in minutes, between <code>5</code> and <code>240</code>).\n\n' +
        'Examples: <code>30</code>, <code>45</code>, <code>60</code>, <code>90</code>\nSend <code>cancel</code> to go back.',
      reply_markup: cancel,
    });
    return true;
  }
  await kv.delete(pendingKey(cq.from.id));
  let note = '';
  if (action === 'alstart') {
    const time = parseAlertTime(args.join(':'));
    if (!time) return true;
    group.alert_start_time_ist = time;
    note = '1st Morning Alert set to ' + formatTime(time) + ' IST';
  }
  if (action === 'alcad') {
    const mode = args[0];
    if (!Object.hasOwn(cadenceNames, mode)) return true;
    group.alert_cadence_mode = mode;
    note = 'Cadence updated to ' + cadenceNames[mode];
  }
  if (action === 'aldel_toggle') {
    group.alert_delete_on_start = group.alert_delete_on_start === false;
    note = 'Delete all alerts on quiz start: ' + (group.alert_delete_on_start ? 'ON' : 'OFF');
  }
  if (note) await saveAutoQuizConfig(root);
  await edit(renderAlertTiming(group, note));
  return true;
}

export async function consumeAlertTimingInput(msg) {
  if (msg.chat?.type !== 'private' || !msg.text || !await isOwner(msg.from?.id)) return false;
  const key = pendingKey(msg.from.id);
  const pending = await kv.get(key);
  if (!pending) return false;
  const raw = msg.text.trim();
  const reply = (text) => api.sendMessage({
    chat_id: msg.chat.id, text, parse_mode: 'HTML', reply_parameters: { message_id: msg.message_id },
  });
  if (/^\/?cancel$/i.test(raw)) {
    await kv.delete(key);
    await reply(pending.time ? '❌ Alert start time update cancelled.' : '❌ Custom interval update cancelled.');
    return true;
  }
  if (raw.startsWith('/')) return false;
  const time = pending.time ? parseAlertTime(raw) : null;
  const interval = /^[+-]?\d+$/.test(raw) ? Number(raw) : 0;
  if (pending.time && !time) {
    await reply('❌ Invalid time. Try <code>8:00 AM</code>, <code>7:30 AM</code>, or <code>09:15</code>.');
    return true;
  }
  if (!pending.time && (interval < 5 || interval > 240)) {
    await reply('❌ Please enter a number between 5 and 240 minutes.');
    return true;
  }
  const root = await loadAutoQuizConfig();
  const group = root.groups[pending.key];
  if (!group) {
    await kv.delete(key);
    return false;
  }
  if (pending.time) group.alert_start_time_ist = time;
  else {
    group.alert_cadence_mode = 'custom';
    group.alert_interval_minutes = interval;
  }
  await saveAutoQuizConfig(root);
  await kv.delete(key);
  await reply(pending.time
    ? '✅ 1st Morning Quiz Alert set to <b>' + formatTime(time) + ' IST</b>.'
    : '✅ Custom Quiz Alert Interval set to <b>every ' + interval + ' minutes</b> (tightening to 5m → 2m before quiz).');
  return true;
}

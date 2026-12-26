import { kv, tasks } from 'sdk';
import { api } from './tg_api.js';
import { escapeHtml, getIstParts, isOwner, nowSec, safeKvDel } from './config.js';

const VS_STATE_KEY = 'elisha:video_story_v99';
const VS_WIZ_KEY = (uid) => `elisha:vs_wiz:${uid}`;

export async function loadVideoStoryState() {
  const st = await kv.get(VS_STATE_KEY).catch(() => null);
  const base = {
    title: 'ELISHA 7-Day Video Story',
    autoEnabled: true,
    autoTime: '21:00',
    currentDay: 1,
    lastSentDate: '',
    startBtnMode: 'all_users',
    episodes: {}, // { "1": { fileId, caption, addedAt }, ... }
  };
  return st && typeof st === 'object' ? { ...base, ...st, episodes: st.episodes || {} } : base;
}

export async function saveVideoStoryState(st) {
  await kv.set(VS_STATE_KEY, st).catch(() => {});
  return st;
}

export async function clearVideoStoryWizard(uid) {
  await safeKvDel(VS_WIZ_KEY(uid));
}

export async function renderVideoStoryStudio() {
  const st = await loadVideoStoryState();
  const epLines = [];
  for (let d = 1; d <= 7; d++) {
    const ep = st.episodes[String(d)];
    epLines.push(
      ep
        ? `• <b>Day ${d}:</b> 🟢 Ready — <i>${escapeHtml(String(ep.caption || 'Video Reel').slice(0, 42))}</i>`
        : `• <b>Day ${d}:</b> ⚪ Empty`
    );
  }
  const uploadedCnt = Object.keys(st.episodes).length;
  const text =
    '🎬 <b>ELISHA 7-DAY DM VIDEO STORY ENGINE</b>\n' +
    '━━━━━━━━━━━━━━━━━━\n' +
    `• <b>Series:</b> ${escapeHtml(st.title)}\n` +
    `• <b>Auto-Daily Broadcast:</b> ${st.autoEnabled ? '🟢 ON' : '⚪ OFF'} at <code>${escapeHtml(st.autoTime)} IST</code>\n` +
    `• <b>Next Auto Day:</b> <code>Day ${st.currentDay}/7</code>  ·  <b>Uploaded:</b> <code>${uploadedCnt}/7</code>\n` +
    `• <b>Catch-Up Button (Day 2..7):</b> <code>▶️ Shuru se dekhe (Day 1)</code>\n\n` +
    epLines.join('\n') +
    '\n\n<i>Tap any Day button to upload a video + bilingual caption, or Broadcast Now!</i>';

  return {
    text,
    reply_markup: {
      inline_keyboard: [
        [
          { text: '📹 Upload Day 1', callback_data: 'vs:up:1' },
          { text: '📹 Upload Day 2', callback_data: 'vs:up:2' },
          { text: '📹 Upload Day 3', callback_data: 'vs:up:3' },
        ],
        [
          { text: '📹 Upload Day 4', callback_data: 'vs:up:4' },
          { text: '📹 Upload Day 5', callback_data: 'vs:up:5' },
          { text: '📹 Upload Day 6', callback_data: 'vs:up:6' },
        ],
        [
          { text: '📹 Upload Day 7', callback_data: 'vs:up:7' },
          { text: `🚀 Broadcast Day ${st.currentDay}`, callback_data: `vs:bc:${st.currentDay}` },
        ],
        [
          { text: `⏰ Auto: ${st.autoEnabled ? 'ON' : 'OFF'}`, callback_data: 'vs:togauto' },
          { text: `🕘 Time: ${st.autoTime} IST`, callback_data: 'vs:cycletime' },
        ],
        [
          { text: `⏭ Next Day: ${st.currentDay}`, callback_data: 'vs:cycleday' },
          { text: '👁 Preview Current', callback_data: `vs:watch:${st.currentDay}` },
        ],
        [{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }],
      ],
    },
  };
}

export async function triggerVideoStoryBroadcast(dayNum, ownerId) {
  const st = await loadVideoStoryState();
  const ep = st.episodes[String(dayNum)];
  if (!ep || !ep.fileId) {
    return { ok: false, error: `Day ${dayNum} ka video abhi upload nahi hai.` };
  }
  const caption =
    `🎬 <b>${escapeHtml(st.title)} — Day ${dayNum}/7</b>\n` +
    '━━━━━━━━━━━━━━━━━━\n' +
    `${ep.caption || 'Watch today\'s episode ✨'}`;

  const replyMarkup =
    dayNum >= 2 && st.episodes['1']
      ? { inline_keyboard: [[{ text: '▶️ Shuru se dekhe (Day 1)', callback_data: 'vs:watch:1' }]] }
      : null;

  await tasks.enqueue('broadcast_chunk', {
    kind: 'video_story',
    fileId: ep.fileId,
    caption,
    replyMarkup,
    dayNum,
    offset: 0,
    sent: 0,
    failed: 0,
    ownerId,
  });
  return { ok: true, dayNum };
}

export async function tryConsumeVideoStoryUpload(msg) {
  if (!msg || msg.chat?.type !== 'private') return false;
  const uid = msg.from?.id || 0;
  if (!(await isOwner(uid))) return false;
  const wiz = await kv.get(VS_WIZ_KEY(uid)).catch(() => null);
  if (!wiz || !wiz.day) return false;

  const vid = msg.video || msg.document;
  if (!vid || !vid.file_id) {
    await api.sendMessage({
      chat_id: msg.chat.id,
      text: `📹 Please send a <b>Video</b> for <b>Day ${wiz.day}</b> (with optional Hinglish+English caption), or send <code>/cancel</code>.`,
      parse_mode: 'HTML',
    }).catch(() => {});
    return true;
  }

  const st = await loadVideoStoryState();
  st.episodes[String(wiz.day)] = {
    fileId: vid.file_id,
    caption: String(msg.caption || `Day ${wiz.day} Reel ✨`).slice(0, 900),
    addedAt: nowSec(),
  };
  await saveVideoStoryState(st);
  await clearVideoStoryWizard(uid);

  const view = await renderVideoStoryStudio();
  await api.sendMessage({
    chat_id: msg.chat.id,
    text: `✅ <b>Saved Day ${wiz.day} Video Reel!</b> (Permanent Telegram file_id cached)\n\n${view.text}`,
    parse_mode: 'HTML',
    reply_markup: view.reply_markup,
  }).catch(() => {});
  return true;
}

export async function handleVideoStoryCallback(cq) {
  const data = String(cq.data || '');
  if (!data.startsWith('vs:')) return false;
  const parts = data.split(':');
  const act = parts[1];
  const uid = cq.from?.id || 0;

  // Member & Owner Catch-Up Binge Watch (`vs:watch:{day}`)
  if (act === 'watch') {
    const dayNum = Math.max(1, Math.min(7, Number(parts[2] || 1)));
    const st = await loadVideoStoryState();
    const ep = st.episodes[String(dayNum)];
    if (!ep || !ep.fileId) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Day ${dayNum} abhi publish nahi hua hai!`, show_alert: true }).catch(() => {});
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Sending Day ${dayNum}...` }).catch(() => {});
    const nav = [];
    if (dayNum > 1 && st.episodes[String(dayNum - 1)]) nav.push({ text: `◀ Day ${dayNum - 1}`, callback_data: `vs:watch:${dayNum - 1}` });
    if (dayNum < 7 && st.episodes[String(dayNum + 1)]) nav.push({ text: `Next: Day ${dayNum + 1} ▶`, callback_data: `vs:watch:${dayNum + 1}` });
    await api.sendVideo({
      chat_id: cq.message.chat.id,
      video: ep.fileId,
      caption: `🎬 <b>${escapeHtml(st.title)} — Day ${dayNum}/7</b>\n━━━━━━━━━━━━━━━━━━\n${ep.caption || ''}`,
      parse_mode: 'HTML',
      ...(nav.length ? { reply_markup: { inline_keyboard: [nav] } } : {}),
    }).catch(() => {});
    return true;
  }

  if (!(await isOwner(uid))) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
    return true;
  }

  if (act === 'up') {
    const dayNum = Math.max(1, Math.min(7, Number(parts[2] || 1)));
    await kv.set(VS_WIZ_KEY(uid), { day: dayNum }, { ttl: 600 }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await api.sendMessage({
      chat_id: cq.message.chat.id,
      text: `📹 <b>Upload Video for Day ${dayNum}/7</b>\nAb seedha apna video clip caption ke saath bhej do (ya cancel karne ke liye <code>/cancel</code>).`,
      parse_mode: 'HTML',
    }).catch(() => {});
    return true;
  }

  if (act === 'bc') {
    const dayNum = Math.max(1, Math.min(7, Number(parts[2] || 1)));
    const res = await triggerVideoStoryBroadcast(dayNum, uid);
    await api.answerCallbackQuery({
      callback_query_id: cq.id,
      text: res.ok ? `🚀 Day ${dayNum} Video Story broadcast started!` : res.error,
      show_alert: true,
    }).catch(() => {});
    return true;
  }

  const st = await loadVideoStoryState();
  if (act === 'togauto') {
    st.autoEnabled = !st.autoEnabled;
  } else if (act === 'cycletime') {
    const times = ['07:00', '08:00', '19:00', '20:00', '21:00', '22:00'];
    st.autoTime = times[(times.indexOf(st.autoTime) + 1) % times.length];
  } else if (act === 'cycleday') {
    st.currentDay = (st.currentDay % 7) + 1;
  }
  await saveVideoStoryState(st);
  await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Updated ✅' }).catch(() => {});
  const v = await renderVideoStoryStudio();
  await api.editMessageText({
    chat_id: cq.message.chat.id,
    message_id: cq.message.message_id,
    text: v.text,
    parse_mode: 'HTML',
    reply_markup: v.reply_markup,
  }).catch(() => {});
  return true;
}

export async function tickVideoStoryAutoBroadcast() {
  const st = await loadVideoStoryState();
  if (!st.autoEnabled) return;
  const ist = getIstParts();
  const hhmm = `${String(ist.hour).padStart(2, '0')}:${String(ist.minute).padStart(2, '0')}`;
  if (hhmm !== st.autoTime || st.lastSentDate === ist.dayKey) return;
  const dayNum = Number(st.currentDay || 1);
  if (!st.episodes[String(dayNum)]?.fileId) return;

  st.lastSentDate = ist.dayKey;
  st.currentDay = (dayNum % 7) + 1;
  await saveVideoStoryState(st);
  await triggerVideoStoryBroadcast(dayNum, 8949872235);
}

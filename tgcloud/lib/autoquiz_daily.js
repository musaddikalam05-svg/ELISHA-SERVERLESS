import { kv } from 'sdk';
import { api } from './tg_api.js';
import { escapeHtml, getIstParts } from './config.js';
import { quizTimeToday, refreshAutoQuizAlert, tickAutoQuizAlert } from './quiz_alert_delivery.js';
import { pickRandomQuestion, sendQuestionPoll } from './quiz_engine.js';

const SEED_AUTOQUIZ = {"global_enabled": true, "active_group_id": "-1004424008724", "groups": {"-1004330276886": {"chat_id": -1004330276886, "group_title": "✨ 𝚃𝙷𝙴 𝚂𝙲𝙷𝙾𝙻𝙰𝚁'𝚂 𝚁𝙴𝙰𝙻𝙼 👑", "thread_id": 4, "enabled": false, "time_ist": "10:52", "question_count": 5, "seconds_per_question": 10, "generation_lead_minutes": 45, "schedule": {"MON": {"items": [{"subject": "Physics", "chapter": "System of Particles and Rotational Motion"}]}, "TUE": {"items": [{"subject": "Physical Chemistry", "chapter": "Some Basic Concepts of Chemistry"}, {"subject": "Inorganic Chemistry", "chapter": "Periodic Classification of Elements"}, {"subject": "Inorganic Chemistry", "chapter": "Chemical Bonding and Molecular Structure"}, {"subject": "Physical Chemistry", "chapter": "Electrochemistry"}]}, "WED": {"items": [{"subject": "Botany", "chapter": "The Living World"}, {"subject": "Botany", "chapter": "Cell: The Unit of Life"}, {"subject": "Botany", "chapter": "Plant Kingdom"}, {"subject": "Botany", "chapter": "Biological Classification"}]}, "THU": {"items": []}, "FRI": {"items": [{"subject": "Botany", "chapter": "The Living World"}, {"subject": "Botany", "chapter": "Biological Classification"}, {"subject": "Botany", "chapter": "Cell Cycle and Cell Division"}, {"subject": "Botany", "chapter": "Plant Kingdom"}]}, "SAT": {"items": [{"subject": "Physics", "chapter": "System of Particles and Rotational Motion"}, {"subject": "Physical Chemistry", "chapter": "Some Basic Concepts of Chemistry"}, {"subject": "Inorganic Chemistry", "chapter": "Periodic Classification of Elements"}, {"subject": "Botany", "chapter": "The Living World"}, {"subject": "Botany", "chapter": "Biological Classification"}]}, "SUN": {"items": []}}, "last_run_day": ""}, "-1004424008724": {"chat_id": -1004424008724, "group_title": "✨𝚂𝙲𝙷𝙾𝙻𝙰𝚁'𝚂 𝙺𝙸𝙽𝙶𝙳𝙾𝙼 ✨", "thread_id": 19, "enabled": false, "time_ist": "19:45", "question_count": 15, "seconds_per_question": 30, "generation_lead_minutes": 45, "schedule": {"MON": {"items": [{"subject": "Physics", "chapter": "Motion in a Straight Line"}, {"subject": "Physics", "chapter": "Units and Measurements"}, {"subject": "Physics", "chapter": "Motion in a Plane"}, {"subject": "Botany", "chapter": "The Living World"}, {"subject": "Botany", "chapter": "Cell: The Unit of Life"}, {"subject": "Botany", "chapter": "Plant Kingdom"}]}, "TUE": {"items": [{"subject": "Physical Chemistry", "chapter": "Solutions"}, {"subject": "Physical Chemistry", "chapter": "Some Basic Concepts of Chemistry"}, {"subject": "Physical Chemistry", "chapter": "Redox Reactions"}, {"subject": "Zoology", "chapter": "Body Fluids and Circulation"}, {"subject": "Zoology", "chapter": "Locomotion and Movement"}, {"subject": "Zoology", "chapter": "Structural Organisation in Animals"}]}, "WED": {"items": [{"subject": "Botany", "chapter": "The Living World"}, {"subject": "Botany", "chapter": "Cell: The Unit of Life"}, {"subject": "Botany", "chapter": "Plant Kingdom"}, {"subject": "Botany", "chapter": "Biological Classification"}]}, "THU": {"items": [{"subject": "Botany", "chapter": "The Living World"}, {"subject": "Botany", "chapter": "Cell: The Unit of Life"}, {"subject": "Botany", "chapter": "Plant Kingdom"}, {"subject": "Zoology", "chapter": "Body Fluids and Circulation"}, {"subject": "Zoology", "chapter": "Locomotion and Movement"}, {"subject": "Zoology", "chapter": "Structural Organisation in Animals"}]}, "FRI": {"items": [{"subject": "Physics", "chapter": "Motion in a Straight Line"}, {"subject": "Physics", "chapter": "Units and Measurements"}, {"subject": "Physics", "chapter": "Motion in a Plane"}, {"subject": "Botany", "chapter": "The Living World"}, {"subject": "Botany", "chapter": "Cell: The Unit of Life"}, {"subject": "Botany", "chapter": "Plant Kingdom"}]}, "SAT": {"items": [{"subject": "Physical Chemistry", "chapter": "Solutions"}, {"subject": "Physical Chemistry", "chapter": "Some Basic Concepts of Chemistry"}, {"subject": "Physical Chemistry", "chapter": "Redox Reactions"}, {"subject": "Zoology", "chapter": "Body Fluids and Circulation"}, {"subject": "Zoology", "chapter": "Locomotion and Movement"}, {"subject": "Zoology", "chapter": "Structural Organisation in Animals"}]}, "SUN": {"items": [{"subject": "Physics", "chapter": "Motion in a Straight Line"}, {"subject": "Physics", "chapter": "Units and Measurements"}, {"subject": "Physical Chemistry", "chapter": "Solutions"}, {"subject": "Physical Chemistry", "chapter": "Some Basic Concepts of Chemistry"}, {"subject": "Botany", "chapter": "The Living World"}, {"subject": "Botany", "chapter": "Cell: The Unit of Life"}, {"subject": "Zoology", "chapter": "Body Fluids and Circulation"}, {"subject": "Zoology", "chapter": "Locomotion and Movement"}, {"subject": "Mathematics", "chapter": "Binomial Theorem"}]}}, "last_run_day": ""}}};
const AQ_KV_KEY = 'elisha:autoquiz_daily_v2';
const DAYS_ORDER = ['SUN', 'MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT'];

export async function loadAutoQuizConfig() {
  const saved = await kv.get(AQ_KV_KEY).catch(() => null);
  if (saved && typeof saved === 'object' && saved.groups) return saved;
  return JSON.parse(JSON.stringify(SEED_AUTOQUIZ));
}

const ALERT_CONTENT_FIELDS = ['enabled', 'alerts_enabled', 'chat_id', 'group_title', 'thread_id', 'time_ist',
  'question_count', 'seconds_per_question', 'title_template', 'schedule', 'alert_start_time_ist',
  'alert_cadence_mode', 'alert_interval_minutes', 'alert_delete_on_start'];

export async function saveAutoQuizConfig(cfg, { refresh = true } = {}) {
  const previous = refresh ? await loadAutoQuizConfig() : null;
  await kv.set(AQ_KV_KEY, cfg);
  if (previous) {
    const now = Date.now();
    for (const [key, group] of Object.entries(cfg.groups)) {
      if (!ALERT_CONTENT_FIELDS.some((field) =>
        JSON.stringify(previous.groups[key]?.[field]) !== JSON.stringify(group[field]))) continue;
      for (let days = 0; days < 7; days++) {
        const { due, weekdayIndex } = quizTimeToday(group, now + days * 86400_000);
        const items = group.schedule?.[DAYS_ORDER[weekdayIndex]]?.items || [];
        if (!items.length || !Number.isFinite(due)) continue;
        await refreshAutoQuizAlert(group, items, now, due, { sendIfMissing: Boolean(cfg.global_enabled) })
          .catch((error) => console.warn('AutoQuiz alert refresh failed', group.chat_id, error.message));
        break;
      }
    }
  }
  return cfg;
}

function getOrCreateGroupEntry(cfg, chatId, title = '', threadId = 0) {
  const key = String(chatId || cfg.active_group_id || '0');
  if (!cfg.groups[key]) {
    cfg.groups[key] = {
      chat_id: Number(key) || 0,
      group_title: title || `Group ${key}`,
      thread_id: Number(threadId || 0),
      enabled: false,
      time_ist: '20:00',
      question_count: 10,
      seconds_per_question: 30,
      generation_lead_minutes: 45,
      schedule: {},
      last_run_day: '',
    };
  }
  return cfg.groups[key];
}

export async function runAutoQuizSession(gcfg, dayOverride = '') {
  const istNow = new Date(Date.now() + 5.5 * 3600 * 1000);
  const dayKey = dayOverride || DAYS_ORDER[istNow.getUTCDay()];
  const dayPlan = gcfg.schedule?.[dayKey]?.items || [];
  const sub = dayPlan[0]?.subject || '';
  const chap = dayPlan[0]?.chapter || '';
  const count = Math.max(1, Math.min(10, Number(gcfg.question_count || 5)));

  await api.sendMessage({
    chat_id: gcfg.chat_id,
    text:
      `🎯 <b>ELISHA DAILY AUTOQUIZ (${dayKey})</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `📚 <b>Subject:</b> ${escapeHtml(sub || 'Mixed NEET')}${chap ? ` — ${escapeHtml(chap)}` : ''}\n` +
      `📝 <b>Questions:</b> <code>${count}</code> · <i>Get ready!</i>`,
    parse_mode: 'HTML',
    ...(gcfg.thread_id ? { message_thread_id: gcfg.thread_id } : {}),
  }).catch(() => {});

  let sent = 0;
  for (let i = 0; i < count; i++) {
    const q = await pickRandomQuestion({ subject: sub, chapter: chap });
    if (!q) break;
    await sendQuestionPoll(gcfg.chat_id, q, { threadId: gcfg.thread_id || 0, prefixTag: `AQ ${i + 1}/${count}` }).catch(() => {});
    sent += 1;
  }
  return sent;
}

export async function tickDailyAutoQuiz(now = Date.now()) {
  const cfg = await loadAutoQuizConfig();
  if (!cfg.global_enabled) return;
  const ist = getIstParts(new Date(now));
  let changed = false;
  for (const group of Object.values(cfg.groups || {})) {
    if (!group.enabled || !group.chat_id) continue;
    const { due, weekdayIndex } = quizTimeToday(group, now);
    const day = DAYS_ORDER[weekdayIndex];
    const items = group.schedule?.[day]?.items || [];
    if (!items.length || !Number.isFinite(due)) continue;
    await tickAutoQuizAlert(group, items, now, due).catch((error) => console.warn('AutoQuiz alert failed', group.chat_id, error.message));
    if (now < due || now > due + 300_000 || group.last_run_day === ist.dayKey) continue;
    const claim = 'autoquiz-run:' + group.chat_id + ':' + ist.dayKey;
    if (!await kv.add(claim, true, { ttl: 600 })) continue;
    await runAutoQuizSession(group, day).catch(() => {});
    group.last_run_day = ist.dayKey;
    changed = true;
  }
  if (changed) await saveAutoQuizConfig(cfg, { refresh: false });
}

export async function handleAutoQuizCommand(cmd, arg, msg) {
  const chatId = msg.chat.id;
  const isPrivate = msg.chat.type === 'private';
  const threadId = msg.message_thread_id || 0;
  const cfg = await loadAutoQuizConfig();
  const targetCid = isPrivate ? Number(cfg.active_group_id || Object.keys(cfg.groups)[0] || chatId) : chatId;
  const gcfg = getOrCreateGroupEntry(cfg, targetCid, msg.chat.title || '', threadId);

  if (cmd === 'autoquizhelp') {
    await api.sendMessage({
      chat_id: chatId,
      text:
        '🎯 <b>ELISHA DAILY AUTOQUIZ COMMANDS</b>\n' +
        '━━━━━━━━━━━━━━━━━━\n' +
        '• <code>/autoquizsetgroup</code> — Bind current group/topic\n' +
        '• <code>/autoquizon</code> / <code>/autoquizoff</code> — Toggle daily schedule\n' +
        '• <code>/autoquizset MON Physics | Laws of Motion</code> — Set weekday syllabus\n' +
        '• <code>/autoquizsettime 20:30</code> — Set daily IST launch time\n' +
        '• <code>/autoquizcount 10</code> — Set questions per run (1–10)\n' +
        '• <code>/autoquiztimer 30</code> — Set seconds per question\n' +
        '• <code>/autoquizlead 45</code> — Set pre-quiz alert lead minutes\n' +
        '• <code>/autoquizstatus</code> — View full Mon–Sun schedule\n' +
        '• <code>/autoquiztest</code> — Run an immediate test session',
      parse_mode: 'HTML',
      ...(threadId ? { message_thread_id: threadId } : {}),
    });
    return true;
  }

  if (cmd === 'autoquizsetgroup' && !isPrivate) {
    cfg.active_group_id = String(chatId);
    gcfg.chat_id = chatId;
    gcfg.group_title = msg.chat.title || `Group ${chatId}`;
    gcfg.thread_id = threadId;
    await saveAutoQuizConfig(cfg);
    await api.sendMessage({ chat_id: chatId, text: `🎯 Bound AutoQuiz target to <b>${escapeHtml(gcfg.group_title)}</b> (Topic: <code>${threadId || 'General'}</code>).`, parse_mode: 'HTML', ...(threadId ? { message_thread_id: threadId } : {}) });
    return true;
  }

  if (cmd === 'autoquizon' || cmd === 'autoquizoff') {
    gcfg.enabled = cmd === 'autoquizon';
    await saveAutoQuizConfig(cfg);
    await api.sendMessage({ chat_id: chatId, text: `🎯 Daily AutoQuiz for <b>${escapeHtml(gcfg.group_title)}</b>: <b>${gcfg.enabled ? '🟢 ON' : '⚪ OFF'}</b> (at <code>${escapeHtml(gcfg.time_ist)} IST</code>)`, parse_mode: 'HTML', ...(threadId ? { message_thread_id: threadId } : {}) });
    return true;
  }

  if (cmd === 'autoquizsettime') {
    const m = arg.match(/^(\d{1,2}):(\d{2})$/);
    if (!m) {
      await api.sendMessage({ chat_id: chatId, text: 'Usage: <code>/autoquizsettime 20:30</code> (24h IST)', parse_mode: 'HTML' });
      return true;
    }
    gcfg.time_ist = `${m[1].padStart(2, '0')}:${m[2]}`;
    await saveAutoQuizConfig(cfg);
    await api.sendMessage({ chat_id: chatId, text: `⏰ Daily AutoQuiz time set to <code>${gcfg.time_ist} IST</code>.`, parse_mode: 'HTML' });
    return true;
  }

  if (cmd === 'autoquizcount') {
    const n = Math.max(1, Math.min(10, Number(arg || 5)));
    gcfg.question_count = n;
    await saveAutoQuizConfig(cfg);
    await api.sendMessage({ chat_id: chatId, text: `📝 AutoQuiz question count set to <code>${n}</code>.`, parse_mode: 'HTML' });
    return true;
  }

  if (cmd === 'autoquiztimer') {
    const s = Math.max(10, Math.min(120, Number(arg || 30)));
    gcfg.seconds_per_question = s;
    await saveAutoQuizConfig(cfg);
    await api.sendMessage({ chat_id: chatId, text: `⏱️ AutoQuiz timer set to <code>${s}s</code> per question.`, parse_mode: 'HTML' });
    return true;
  }

  if (cmd === 'autoquizlead') {
    const m = Math.max(5, Math.min(180, Number(arg || 45)));
    gcfg.generation_lead_minutes = m;
    await saveAutoQuizConfig(cfg);
    await api.sendMessage({ chat_id: chatId, text: `🔔 AutoQuiz lead reminder set to <code>${m} min</code> before launch.`, parse_mode: 'HTML' });
    return true;
  }

  if (cmd === 'autoquizset') {
    const parts = arg.split(/\s+/);
    const day = (parts[0] || '').toUpperCase().slice(0, 3);
    const rest = parts.slice(1).join(' ').trim();
    if (!['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN'].includes(day) || !rest) {
      await api.sendMessage({ chat_id: chatId, text: 'Usage: <code>/autoquizset MON Physics | Kinematics</code>', parse_mode: 'HTML' });
      return true;
    }
    const [sub, chap] = rest.split('|').map((x) => x.trim());
    gcfg.schedule = gcfg.schedule || {};
    gcfg.schedule[day] = { items: [{ subject: sub || 'Biology', chapter: chap || '' }] };
    await saveAutoQuizConfig(cfg);
    await api.sendMessage({ chat_id: chatId, text: `✅ Set <b>${day}</b> AutoQuiz → <b>${escapeHtml(sub)}</b>${chap ? ` (${escapeHtml(chap)})` : ''}`, parse_mode: 'HTML' });
    return true;
  }

  if (cmd === 'autoquiztest') {
    const sent = await runAutoQuizSession({ ...gcfg, chat_id: isPrivate ? gcfg.chat_id || chatId : chatId, thread_id: isPrivate ? gcfg.thread_id : threadId, question_count: Math.min(3, gcfg.question_count || 3) });
    if (isPrivate && gcfg.chat_id && gcfg.chat_id !== chatId) {
      await api.sendMessage({ chat_id: chatId, text: `✅ Fired AutoQuiz test (<code>${sent}</code> polls) into <code>${gcfg.chat_id}</code>!`, parse_mode: 'HTML' });
    }
    return true;
  }

  if (cmd === 'autoquizstatus') {
    const schedLines = ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN'].map((d) => {
      const it = gcfg.schedule?.[d]?.items?.[0];
      return `• <b>${d}:</b> ${it ? `${escapeHtml(it.subject)}${it.chapter ? ' — ' + escapeHtml(it.chapter) : ''}` : '<i>Mixed NEET</i>'}`;
    });
    await api.sendMessage({
      chat_id: chatId,
      text:
        `🎯 <b>DAILY AUTOQUIZ STATUS</b>\n` +
        '━━━━━━━━━━━━━━━━━━\n' +
        `• <b>Group:</b> ${escapeHtml(gcfg.group_title)} (<code>${gcfg.chat_id}</code>)\n` +
        `• <b>Enabled:</b> ${gcfg.enabled ? '🟢 ON' : '⚪ OFF'}  ·  <b>Time:</b> <code>${escapeHtml(gcfg.time_ist)} IST</code>\n` +
        `• <b>Questions:</b> <code>${gcfg.question_count}</code> · <b>Timer:</b> <code>${gcfg.seconds_per_question}s</code> · <b>Lead:</b> <code>${gcfg.generation_lead_minutes}m</code>\n\n` +
        schedLines.join('\n'),
      parse_mode: 'HTML',
      ...(threadId ? { message_thread_id: threadId } : {}),
    });
    return true;
  }

  return false;
}

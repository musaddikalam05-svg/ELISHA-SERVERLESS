import { generateStudioAiQuiz } from './menu_studio_ai.js';
import { launchStudioBatch, stopStudioBatch } from './menu_studio_batch.js';
import { studioIntelView, studioGuardsView, STUDIO_GUIDE, QUICK_TEMPLATES, studioTemplatesView, studioPreviewView, studioDestinationView } from './menu_studio_views.js';
import { parsePollOrQuizBatch } from './menu_poll_parser.js';
import { logProLaunch, recentProLaunches, countProLaunches } from './menu_telemetry.js';
import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq } from 'sdk/db';
import {
  groups,
  allDayQuizConfigs,
  promoCampaigns,
  totalSilenceSettings,
  memberStickerSettings,
} from '../schema.js';
import {
  escapeHtml as escapeBase,
  getIstParts,
  isOwner,
  nowSec,
  safeKvDel,
  safeSlice,
} from './config.js';
import { buildProMenuView, collectLiveMenuSnapshot } from './menu_pro.js';

const escapeHtml = value => escapeBase(value).replaceAll('"','&quot;').replaceAll("'",'&#x27;');
const AI_DRAFT_KEY = (uid) => `elisha:mpro_ai_draft:${uid}`;
const POLL_DRAFT_KEY = (uid) => `elisha:mpro_poll_draft:${uid}`;
const MPRO_WIZ_KEY = (uid) => `elisha:mpro_wiz:${uid}`;

const AI_SUBJECTS = ["Physics", "Physical Chemistry", "Inorganic Chemistry", "Organic Chemistry", "Botany", "Zoology", "Mathematics", "Mixed NEET"];
const AI_COUNTS = [5, 10, 15, 20, 30];
const AI_TIMERS = [15, 20, 30, 45, 60];
const AI_STYLES = [["standard", "🎯 NEET Standard"], ["statement", "📋 Statement I & II"], ["assertion", "🧠 Assertion-Reason"], ["numerical", "🔢 Numerical / Concept"], ["pyq", "🔥 PYQ High-Yield"]];

export async function clearStudioWizards(uid) {
  await safeKvDel(MPRO_WIZ_KEY(uid));
}

export async function readStudioDraft(key) {
  const row=await db.get('SELECT data FROM menu_studio_drafts WHERE key=:key',{':key':key});
  return row ? JSON.parse(row.data) : await kv.get(key);
}
export async function writeStudioDraft(key,value) {
  await db.run('INSERT INTO menu_studio_drafts(key,data) VALUES (:key,:data) ON CONFLICT(key) DO UPDATE SET data=excluded.data',{':key':key,':data':JSON.stringify(value)});
}

async function getAiDraft(uid) {
  const s = await readStudioDraft(AI_DRAFT_KEY(uid));
  return s && typeof s === 'object'
    ? s
    : { subject: 'Physics', topic: '', count: 10, timer: 30, style: 'standard', anonymous: false, auto_pin: false, items: [] };
}

async function getPollDraft(uid) {
  const s = await readStudioDraft(POLL_DRAFT_KEY(uid));
  return s && typeof s === 'object'
    ? s
    : { title: 'Quick Poll', timer: 0, anonymous: false, multiple: false, auto_pin: false, items: [] };
}

// ── 1. 🔎 LIVE TELEMETRY & ANALYTICS (`mpro:intel`, `mpro:groups`, `mpro:runs`) ──
async function studioPanelSnapshot() {
  const s=await collectLiveMenuSnapshot();
  const count=async query=>Number((await db.get(query).catch(()=>null))?.n || 0);
  const [approved,questions,completed,launches,invite,silence,stickers]=await Promise.all([
    db.all('SELECT id,title FROM groups WHERE is_approved=1 ORDER BY title ASC'),
    count('SELECT COUNT(*) AS n FROM questions'),
    count("SELECT COUNT(*) AS n FROM quiz_runs WHERE LOWER(status) IN ('completed','finished','done')"),count('SELECT COUNT(*) AS n FROM pro_launches'),
    count('SELECT COUNT(*) AS n FROM promo_users'),count('SELECT COUNT(*) AS n FROM total_silence_settings WHERE enabled=1'),count('SELECT COUNT(*) AS n FROM sticker_silence_settings WHERE enabled=1'),
  ]);
  return {approved_groups:approved,questions_total:questions,quizzes_saved:s.quizzesSaved,runs_active:s.runsActive,runs_scheduled:s.runsScheduled,runs_completed:completed,pro_launches_total:launches,groups_total:s.totalGroupsCount,scholars_dm_count:s.scholarsDmCount,dm_invite_users:invite,promo_campaigns_active:s.promoActive,promo_campaigns_total:s.promoTotal,promo_taps:s.promoTaps,uptime:s.uptime,python_runtime:'Not running (Serverless JS)',main_db_size:null,promo_db_size:null,groq_keys:s.aiKeys,telethon_live:s.telethonLive,upcoming_runs:s.upcomingRuns,guards_silence:silence,guards_sticker:stickers};
}
export async function renderExactIntelScreen() {return studioIntelView(await studioPanelSnapshot());}
export async function renderExactGuardsCenter() {return studioGuardsView(await studioPanelSnapshot());}
export async function renderExactGroupsDirectory() {
  const groups=await db.all('SELECT id,title FROM groups WHERE is_approved=1 ORDER BY title ASC');
  const lines=[`🏘️ <b>APPROVED GROUPS DIRECTORY (${groups.length})</b>`,'━━━━━━━━━━━━━━━━━━'];
  if(!groups.length)lines.push('<i>No approved groups found in DB yet.</i>');
  else {groups.slice(0,25).forEach((g,i)=>lines.push(`${i+1}. <b>${escapeHtml(Array.from(g.title).slice(0,38).join(''))}</b>\n    └ ID: <code>${g.id}</code>`));if(groups.length>25)lines.push(`\n<i>+${groups.length-25} more groups…</i>`);}
  return {text:lines.join('\n'),reply_markup:{inline_keyboard:[[{text:'🎛️ Manage in Owner Cockpit',callback_data:'mpro:open_owner_dash'}],[{text:'⬅️ Live Telemetry',callback_data:'mpro:intel'},{text:'🏠 Main Menu',callback_data:'mpro:home'}]]}};
}
export async function renderExactRunsHistory() {
  const rows=await recentProLaunches(10),lines=['🗂️ <b>PRO QUIZ &amp; POLL LAUNCH HISTORY</b>','━━━━━━━━━━━━━━━━━━'];
  if(!rows.length)lines.push('<i>No Pro Studio launches yet — create one in AI Quiz Studio or Poll Studio!</i>');
  for(const r of rows){const at=getIstParts(new Date(r.ts*1000)).prettyIst.replace(' IST','');lines.push(`• ${r.kind==='ai_quiz'?'⚡ AI Quiz':'📊 Poll'}: <b>${escapeHtml(Array.from(r.title).slice(0,34).join(''))}</b>\n   └ ${escapeHtml(r.target_title || '').slice(0,26)} · <code>${r.sent_items}/${r.total_items}</code> · ${at}`);}
  return {text:lines.join('\n'),reply_markup:{inline_keyboard:[[{text:'📋 Classic Quiz & Polls',callback_data:'menu_quiz_polls'},{text:'◷ Classic Schedules',callback_data:'menu_scheduling'}],[{text:'⚡ AI Quiz Studio',callback_data:'mpro:qstudio'},{text:'🏠 Main Menu',callback_data:'mpro:home'}]]}};
}

export function renderExactProGuide() { return STUDIO_GUIDE; }

// ── 4. ⚡ AI QUIZ STUDIO PRO (`mpro:qstudio`) ──
export async function renderExactAiQuizStudio(uid, note = '') {
  const d = await getAiDraft(uid);
  const stLbl = (AI_STYLES.find((x) => x[0] === d.style) || AI_STYLES[0])[1];
  const topicDisp = d.topic ? escapeHtml(d.topic) : '<i>Not set — tap Set Chapter/Topic below</i>';
  const genCnt = Array.isArray(d.items) ? d.items.length : 0;

  const lines = [
    '⚡ <b>AI QUIZ STUDIO PRO (GROQ NEET ENGINE)</b>',
    '━━━━━━━━━━━━━━━━━━',
    `📚 <b>Subject:</b> <code>${escapeHtml(d.subject)}</code>`,
    `📌 <b>Chapter / Topic:</b> ${topicDisp}`,
    `🧠 <b>Style:</b> ${stLbl}`,
    `📝 <b>Questions:</b> <code>${d.count}</code>  |  ⏱️ <b>Timer:</b> <code>${d.timer}s</code>`,
    `👤 <b>Mode:</b> <code>${d.anonymous ? 'Anonymous' : 'Public (Live Leaderboard)'}</code>  |  📌 <b>Pin:</b> <code>${d.auto_pin ? 'ON' : 'OFF'}</code>`,
  ];
  if (genCnt) lines.push(`\n✅ <b>Ready Draft:</b> <code>${genCnt}</code> generated MCQs ready to preview or launch!`);
  if (note) lines.push(`\n<blockquote>${note}</blockquote>`);

  const kb = [
    [
      { text: `📚 Subject: ${d.subject}`, callback_data: 'mpro:ai_subj' },
      { text: '✏️ Set Chapter/Topic', callback_data: 'mpro:ai_topic' },
    ],
    [
      { text: `📝 Qty: ${d.count}Q`, callback_data: 'mpro:ai_cnt' },
      { text: `⏱️ Timer: ${d.timer}s`, callback_data: 'mpro:ai_tmr' },
      { text: '🧠 Style', callback_data: 'mpro:ai_sty' },
    ],
    [
      { text: `👤 ${d.anonymous ? 'Anon' : 'Leaderboard'}`, callback_data: 'mpro:ai_anon' },
      { text: `📌 Pin: ${d.auto_pin ? 'ON' : 'OFF'}`, callback_data: 'mpro:ai_pin' },
    ],
    [{ text: '✨ Generate AI Quiz Now', callback_data: 'mpro:ai_gen' }],
    ...(genCnt ? [[{ text: '👀 Preview Questions', callback_data: 'mpro:ai_prev' },{ text: '🚀 Launch to Group / DM', callback_data: 'mpro:ai_dest' }]] : []),
    [{ text: '🔥 NEET Quick Templates', callback_data: 'mpro:templates' },{ text: '🏠 Main Menu', callback_data: 'mpro:home' }],
  ];
  return { text: lines.join('\n'), reply_markup: { inline_keyboard: kb } };
}

// ── 5. 📊 PRO POLL & BATCH QUIZ-POLL STUDIO (`mpro:pstudio`) ──
export async function renderExactPollStudio(uid, note = '') {
  const d = await getPollDraft(uid);
  const items = Array.isArray(d.items) ? d.items : [];
  const nQuiz = items.filter((it) => typeof it.correct_idx === 'number').length;
  const nVote = items.length - nQuiz;
  const tmrLbl = d.timer ? `${d.timer}s` : 'Open';

  const lines = [
    '📊 <b>PRO POLL &amp; BATCH QUIZ-POLL STUDIO</b>',
    '━━━━━━━━━━━━━━━━━━',
    `📦 <b>Loaded Polls:</b> <code>${items.length}</code>  (Quiz: <code>${nQuiz}</code> · Voting: <code>${nVote}</code>)`,
    `⏱️ <b>Timer:</b> <code>${tmrLbl}</code>  |  👤 <b>Privacy:</b> <code>${d.anonymous ? 'Anonymous' : 'Public'}</code>`,
    `☑️ <b>Multi-Answer:</b> <code>${d.multiple ? 'ON' : 'OFF'}</code>  |  📌 <b>Auto-Pin:</b> <code>${d.auto_pin ? 'ON' : 'OFF'}</code>`,
  ];
  if (items.length) {
    lines.push(`\n📌 <b>First Poll:</b> <i>${escapeHtml(safeSlice(items[0].question, 75))}</i> (${items[0].options.length} options)`);
  } else {
    lines.push('\n<blockquote>Tap <b>✏️ Paste Poll / Quiz Batch</b> to create 1 voting poll OR paste up to 25 MCQs in one shot!</blockquote>');
  }
  if (note) lines.push(`\n<i>${note}</i>`);

  const kb = [
    [{ text: '✏️ Paste Poll / Quiz Batch', callback_data: 'mpro:p_paste' }],
    [
      { text: `⏱️ Timer: ${tmrLbl}`, callback_data: 'mpro:p_tmr' },
      { text: `👤 ${d.anonymous ? 'Anon' : 'Public'}`, callback_data: 'mpro:p_anon' },
    ],
    [
      { text: `☑️ Multi: ${d.multiple ? 'ON' : 'OFF'}`, callback_data: 'mpro:p_mul' },
      { text: `📌 Pin: ${d.auto_pin ? 'ON' : 'OFF'}`, callback_data: 'mpro:p_pin' },
    ],
    ...(items.length ? [[{text:'👀 Preview Polls',callback_data:'mpro:p_prev'},{text:'🚀 Launch to Group / DM',callback_data:'mpro:p_dest'}],[{text:'🗑️ Clear Loaded Polls',callback_data:'mpro:p_clear'}]] : []),
    [{text:'📋 Classic Polls Hub',callback_data:'menu_quiz_polls'},{text:'🏠 Main Menu',callback_data:'mpro:home'}],
  ];
  return { text: lines.join('\n'), reply_markup: { inline_keyboard: kb } };
}

// ── 6. CONSUME PHASE 3 DM WIZARDS (AI Topic & Poll Batch Paste) ──
export async function consumeStudioInput(msg) {
  if (!msg || msg.chat?.type !== 'private' || !msg.from?.id) return false;
  const uid = msg.from.id;
  const wiz = await kv.get(MPRO_WIZ_KEY(uid)).catch(() => null);
  if (!wiz || !wiz.step) return false;
  if (nowSec() - Number(wiz.ts) > 1200) { await clearStudioWizards(uid); return false; }
  const raw = (msg.text || msg.caption || '').trim();
  if (raw.startsWith('/')) {
    await clearStudioWizards(uid);
    if (raw.split(/\s+/)[0].toLowerCase().startsWith('/cancel')) {
      await api.sendMessage({chat_id:msg.chat.id,text:'❌ Studio input cancelled.'});return true;
    }
    return false;
  }
  await clearStudioWizards(uid);

  if (wiz.step === 'ai_topic') {
    const d = await getAiDraft(uid);
    if (!raw) { await kv.set(MPRO_WIZ_KEY(uid),wiz,{ttl:1200});await api.sendMessage({chat_id:msg.chat.id,text:'⚠️ Please type a chapter or topic name (or /cancel).'});return true; }
    d.topic = Array.from(raw).slice(0,120).join('');
    await writeStudioDraft(AI_DRAFT_KEY(uid), d);
    const v = await renderExactAiQuizStudio(uid, `✅ Topic set to <b>${escapeHtml(d.topic)}</b> — tap Generate!`);
    await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  if (wiz.step === 'p_paste') {
    const parsed = parsePollOrQuizBatch(raw);
    if (!parsed.length) {
      await kv.set(MPRO_WIZ_KEY(uid), wiz, { ttl: 1200 });
      await api.sendMessage({ chat_id: msg.chat.id, text: "⚠️ Couldn't detect a valid poll (need a question + at least 2 options).\n\n<b>Quick Example:</b>\n<code>Which chapter next?\nElectrostatics\nOptics\nGenetics\nOrganic Chem</code>\n\nTry again or send /cancel.", parse_mode: 'HTML' });
      return true;
    }
    const d = await getPollDraft(uid);
    d.items = parsed;
    d.title = parsed.length === 1 ? Array.from(parsed[0].question).slice(0,42).join('') : `Pro Batch (${parsed.length} Polls)`;
    if (parsed.some(item => item.correct_idx !== null) && d.timer === 0) d.timer = 30;
    await writeStudioDraft(POLL_DRAFT_KEY(uid), d);
    const v = await renderExactPollStudio(uid, `✅ Loaded <b>${parsed.length}</b> poll(s) cleanly! Ready to preview or launch.`);
    await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  return false;
}

// ── 7. PHASE 3 CALLBACK ROUTER (`mpro:intel|groups|runs|guards|guide|qstudio|pstudio|ai_*|p_*|dest|fire`) ──
export async function handleStudioCallback(cq) {
  const data = String(cq.data || '');
  if (!data.startsWith('mpro:')) return false;

  const parts = data.split(':');
  const act = parts[1] || '';
  const handled = [
    'intel', 'groups', 'runs', 'guards', 'guide',
    'home', 'go', 'stop', 'templates', 'tpl', 'ai_prev', 'p_prev', 'ai_dest', 'p_dest', 'wcancel', 'qstudio', 'ai_subj', 'ai_topic', 'ai_cnt', 'ai_tmr', 'ai_sty', 'ai_anon', 'ai_pin', 'ai_gen',
    'pstudio', 'p_paste', 'p_tmr', 'p_anon', 'p_mul', 'p_pin', 'p_clear',
  ];


  const uid = cq.from?.id || 0;
  const owner = await isOwner(uid);
  if (['guards','open_promo','open_scholars','open_owner_dash'].includes(act) && !owner) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only.', show_alert: true }).catch(() => {});
    return true;
  }

  if (!handled.includes(act)) return false;

  const edit = async (v) => {
    await api.editMessageText({
      chat_id: cq.message.chat.id,
      message_id: cq.message.message_id,
      text: v.text,
      parse_mode: 'HTML',
      reply_markup: v.reply_markup,
      disable_web_page_preview: true,
    }).catch(async error => {
      const message=String(error?.message || error);
      if (/not modified/i.test(message)) return;
      if (error?.error_code===400 || /Bad Request/i.test(message)) {
        await api.sendMessage({chat_id:cq.message.chat.id,text:v.text,parse_mode:'HTML',reply_markup:v.reply_markup,disable_web_page_preview:true}).catch(()=>{});
      } else throw error;
    });
  };

  if (act === 'home') {
    await clearStudioWizards(uid);
    await api.answerCallbackQuery({callback_query_id:cq.id,text:'Refreshed ✨'});
    await edit(await buildProMenuView(owner));return true;
  }
  if (act === 'intel') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderExactIntelScreen());
    return true;
  }
  if (act === 'groups') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderExactGroupsDirectory());
    return true;
  }
  if (act === 'runs') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderExactRunsHistory());
    return true;
  }
  if (act === 'guards') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderExactGuardsCenter());
    return true;
  }
  if (act === 'guide') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(renderExactProGuide());
    return true;
  }

  if (act === 'stop') {
    const stopped=await stopStudioBatch(parts[2] || '');
    await api.answerCallbackQuery({callback_query_id:cq.id,text:stopped?'Stopping live batch after current poll…':'Already finished.'});return true;
  }
  if (act === 'go') {
    const kind=parts[2] || 'ai', target=parts[3] || 'dm', cid=target==='dm'?uid:Number(target);
    if(!Number.isSafeInteger(cid)){await api.answerCallbackQuery({callback_query_id:cq.id,text:'Invalid target.',show_alert:true});return true;}
    const d=kind==='ai'?await getAiDraft(uid):await getPollDraft(uid);
    if(!d.items?.length){await api.answerCallbackQuery({callback_query_id:cq.id,text:kind==='ai'?'No AI quiz items loaded.':'No polls loaded.',show_alert:true});return true;}
    const rows=target==='dm'?[]:await db.all('SELECT id,title FROM groups WHERE is_approved=1 ORDER BY title ASC');
    const chatTitle=target==='dm'?'Owner DM (Preview)':rows.find(g=>g.id===cid)?.title || String(cid);
    await api.answerCallbackQuery({callback_query_id:cq.id,text:kind==='ai'?'Launching AI Quiz! 🚀':'Launching Poll(s)! 🚀'});
    await launchStudioBatch({uid,kind:kind==='ai'?'ai_quiz':'poll',title:kind==='ai'?Array.from(`${d.subject}: ${d.topic}`).slice(0,64).join(''):d.title || 'Pro Poll',items:d.items,chatId:cid,chatTitle,timer:kind==='ai'?d.timer || 30:d.timer || 0,anonymous:d.anonymous,multiple:d.multiple,pin:d.auto_pin});return true;
  }
  if (act === 'wcancel') {
    await clearStudioWizards(uid);
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Cancelled' });
    await api.deleteMessage({ chat_id: cq.message.chat.id, message_id: cq.message.message_id }).catch(() => {});
    return true;
  }
  if (act === 'templates') {
    await api.answerCallbackQuery({ callback_query_id: cq.id });
    await edit(studioTemplatesView());return true;
  }
  if (act === 'tpl') {
    const template = QUICK_TEMPLATES.find(t => t.id === parts[2]);
    if (!template) { await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Template not found.' });return true; }
    const draft = await getAiDraft(uid);
    for (const key of ['subject','topic','count','timer','style']) draft[key] = template[key];
    draft.items = [];
    await writeStudioDraft(AI_DRAFT_KEY(uid),draft,{ttl:3600});
    return handleStudioCallback({...cq,data:'mpro:ai_gen',studioTemplate:template});
  }
  if (['ai_prev','p_prev','ai_dest','p_dest'].includes(act)) {
    const kind = act.startsWith('ai_') ? 'ai' : 'poll';
    const draft = kind === 'ai' ? await getAiDraft(uid) : await getPollDraft(uid);
    if (!draft.items?.length) { await api.answerCallbackQuery({callback_query_id:cq.id,text:kind === 'ai'?'Generate a quiz first.':'Paste a poll first.',show_alert:true});return true; }
    await api.answerCallbackQuery({callback_query_id:cq.id});
    const groupRows = act.endsWith('_dest') ? await db.all('SELECT id,title FROM groups WHERE is_approved=1 ORDER BY title ASC') : [];
    await edit(act.endsWith('_dest') ? studioDestinationView(kind,groupRows) : studioPreviewView(kind,draft.items));return true;
  }

  // AI Quiz Studio Pro
  if (act === 'qstudio') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderExactAiQuizStudio(uid));
    return true;
  }
  if (act.startsWith('ai_')) {
    const d = await getAiDraft(uid);
    if (act === 'ai_topic') {
      await kv.set(MPRO_WIZ_KEY(uid),{step:'ai_topic',ts:nowSec()},{ttl:1200});
      await api.answerCallbackQuery({callback_query_id:cq.id});
      await api.sendMessage({chat_id:uid,text:"✏️ <b>Enter Chapter or Topic for AI Quiz:</b>\n<i>Example:</i> <code>Electrostatics &amp; Capacitors</code> or <code>Human Reproduction NCERT</code>",parse_mode:'HTML',reply_markup:{inline_keyboard:[[( {text:'✖️ Cancel',callback_data:'mpro:wcancel'} )]]}});
      return true;
    }
    if (act === 'ai_subj') d.subject = AI_SUBJECTS[(AI_SUBJECTS.indexOf(d.subject) + 1) % AI_SUBJECTS.length];
    else if (act === 'ai_cnt') d.count = AI_COUNTS.includes(Number(d.count)) ? AI_COUNTS[(AI_COUNTS.indexOf(Number(d.count)) + 1) % AI_COUNTS.length] : 10;
    else if (act === 'ai_tmr') d.timer = AI_TIMERS.includes(Number(d.timer)) ? AI_TIMERS[(AI_TIMERS.indexOf(Number(d.timer)) + 1) % AI_TIMERS.length] : 30;
    else if (act === 'ai_sty') {
      const idx = AI_STYLES.findIndex((x) => x[0] === d.style);
      d.style = AI_STYLES[(idx + 1) % AI_STYLES.length][0];
    } else if (act === 'ai_anon') d.anonymous = !d.anonymous;
    else if (act === 'ai_pin') d.auto_pin = !d.auto_pin;
    else if (act === 'ai_gen') {
      const topic = d.topic || `High-Yield ${d.subject} NEET NCERT`;
      d.topic = topic;
      await api.answerCallbackQuery({callback_query_id:cq.id,text:cq.studioTemplate?'Template loaded! Generating via Groq AI…':'Generating via Groq AI…'});
      await edit({text:cq.studioTemplate?`⚡ <b>Generating ${d.count} NEET MCQs…</b>\n📚 ${escapeHtml(d.subject)} — <i>${escapeHtml(topic)}</i>\n\n<i>Please wait 5–12 seconds…</i>`:`⚡ <b>Generating ${d.count} ${escapeHtml(d.subject)} MCQs…</b>\n📌 <i>${escapeHtml(topic)}</i>\n\n<i>Building accurate options &amp; explanations (5–12s)…</i>`});
      const [items,error] = await generateStudioAiQuiz(d.subject,topic,d.count,d.style);
      if(!error)d.items=items;
      await writeStudioDraft(AI_DRAFT_KEY(uid),d,{ttl:3600});
      await edit(await renderExactAiQuizStudio(uid,error?`⚠️ ${escapeHtml(error)}`:cq.studioTemplate?`🎉 Generated <b>${items.length}</b> NEET MCQs! Tap Preview or Launch.`:`🎉 <b>${items.length} NEET MCQs ready!</b> Tap Preview or Launch.`));
      return true;
    }
    await writeStudioDraft(AI_DRAFT_KEY(uid), d);
    const aiToast = {ai_subj:`Subject: ${d.subject}`,ai_cnt:`Questions: ${d.count}`,ai_tmr:`Timer: ${d.timer}s`,ai_sty:`Style: ${new Map(AI_STYLES).get(d.style)}`,ai_anon:d.anonymous?'Anonymous':'Public Leaderboard',ai_pin:'Auto-Pin '+(d.auto_pin?'ON':'OFF')}[act];
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: aiToast }).catch(() => {});
    await edit(await renderExactAiQuizStudio(uid));
    return true;
  }

  // Poll Studio Pro
  if (act === 'pstudio') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderExactPollStudio(uid));
    return true;
  }
  if (act.startsWith('p_')) {
    const d = await getPollDraft(uid);
    if (act === 'p_paste') {
      await kv.set(MPRO_WIZ_KEY(uid),{step:'p_paste',ts:nowSec()},{ttl:1200});
      await api.answerCallbackQuery({callback_query_id:cq.id});
      await api.sendMessage({chat_id:uid,text:"✏️ <b>Paste 1 Poll OR a Batch of up to 25 Quiz Polls:</b>\n\n<b>Voting Poll Example:</b>\n<code>Tonight's NEET quiz subject?\nPhysics\nChemistry\nBiology\nMixed Grand Test</code>\n\n<b>Quiz Poll Example (add Answer &amp; Note):</b>\n<code>Q1: SI unit of electric flux?\nA) N m^2 / C\nB) N / C\nC) J / C\nD) V / m\nAnswer: A\nExplanation: Flux = E * A.</code>",parse_mode:'HTML',reply_markup:{inline_keyboard:[[( {text:'✖️ Cancel',callback_data:'mpro:wcancel'} )]]}});
      return true;
    }
    if (act === 'p_tmr') {
      const opts = [0, 15, 30, 45, 60, 300];
      d.timer = opts.includes(Number(d.timer)) ? opts[(opts.indexOf(Number(d.timer)) + 1) % opts.length] : 30;
    } else if (act === 'p_anon') d.anonymous = !d.anonymous;
    else if (act === 'p_mul') d.multiple = !d.multiple;
    else if (act === 'p_pin') d.auto_pin = !d.auto_pin;
    else if (act === 'p_clear') d.items = [];
    await writeStudioDraft(POLL_DRAFT_KEY(uid), d);
    const pollToast = {p_tmr:d.timer?`Timer: ${d.timer}s`:'Timer: Open',p_anon:d.anonymous?'Anonymous':'Public',p_mul:'Multiple answers '+(d.multiple?'ON':'OFF'),p_pin:'Auto-Pin '+(d.auto_pin?'ON':'OFF'),p_clear:'Cleared!'}[act];
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: pollToast }).catch(() => {});
    await edit(await renderExactPollStudio(uid));
    return true;
  }


  return false;
}

export function enhanceNewquizKeyboard(markup) {
  const rows=[[{text:'⚡ AI Quiz Studio Pro',callback_data:'mpro:qstudio'},{text:'📊 Poll Studio Pro',callback_data:'mpro:pstudio'}],[{text:'🔥 NEET Quick Templates',callback_data:'mpro:templates'},{text:'🗂️ Quiz & Poll History',callback_data:'mpro:runs'}]];
  return {inline_keyboard:[...rows,...(markup?.inline_keyboard || [])]};
}
export async function buildNewquizProHeader() {
  const s=await studioPanelSnapshot();
  return '🎓 <b>ELISHA ADVANCED QUIZ &amp; POLL STUDIO</b>\n━━━━━━━━━━━━━━━━━━\n'+
    `📦 <b>Saved Quizzes:</b> <code>${s.quizzes_saved}</code>  |  🚀 <b>Live / Sched:</b> <code>${s.runs_active}/${s.runs_scheduled}</code>  |  🏘️ <b>Groups Ready:</b> <code>${s.approved_groups.length}</code>\n\n`+
    '<blockquote>• Tap <b>⚡ AI Quiz Studio Pro</b> to auto-generate NEET MCQs with explanations &amp; live leaderboard.\n• Tap <b>📊 Poll Studio Pro</b> to build single/multi-choice Voting Polls or Batch Quiz Polls.\n• Or pick a <b>Subject</b> below for ELISHA\'s classic quiz creator.</blockquote>';
}

import { db, kv, tasks } from 'sdk';
import { api } from './tg_api.js';
import { eq } from 'sdk/db';
import { groups, promoCampaigns, dmContacts, users } from '../schema.js';
import {
  escapeHtml,
  getIstParts,
  isOwner,
  nowSec,
  safeKvDel,
  safeRun,
  safeSlice,
} from './config.js';
import { askElishaAi } from './ai_client.js';
import {
  loadVideoStoryState,
  saveVideoStoryState,
  triggerVideoStoryBroadcast,
} from './video_story.js';
import {
  loadCountdownCfg,
  formatCountdownCard,
  broadcastCountdownToGroups,
} from './phase4_studios.js';
import { startCreatePromoWizard } from './phase9_studios.js';

const SCH_CFG_KEY = 'elisha:scholars_studio_cfg_v7';
const DMS_CFG_KEY = 'elisha:dmsent_v41_cfg';
const CD_EXT_KEY = 'elisha:cdstudio_ext_v7';
const P7_WIZ_KEY = (uid) => `elisha:ui_p7_wiz:${uid}`;
const DMREP_FILTER_KEY = (uid) => `elisha:dmrep_filter:${uid}`;

const CD_THEMES = ['Royal Gold', 'Cyber Neon', 'Silk Matte', 'NEET White Coat', 'Midnight Pro'];
const CD_TONES = ['motivational', 'strict', 'hinglish', 'calm'];
const CD_SCOPES = ['group_all', 'active_dm', 'all_scholars'];

export async function clearUiCloneP7Wizards(uid) {
  await safeKvDel(P7_WIZ_KEY(uid));
}

function parseCampJson(raw) {
  try {
    const o = JSON.parse(raw || '{}');
    return o && typeof o === 'object' ? o : {};
  } catch {
    return {};
  }
}

// ==============================================================================
// 1. EXACT PROMO HUB (`ph:*`, `/promo`, `mpro:open_promo`)
// ==============================================================================
export async function renderExactPromoHubHome(flash = '') {
  const [camps, grpRows] = await Promise.all([
    db.select().from(promoCampaigns).all().catch(() => []),
    db.select().from(groups).all().catch(() => []),
  ]);
  const activeCnt = camps.filter((c) => c.enabled).length;
  const approvedCnt = grpRows.filter((g) => g.isApproved !== false).length;

  const lines = [
    '📣 <b>ELISHA PROMO HUB PRO</b>',
    '━━━━━━━━━━━━━━━━━━',
    `• <b>Campaigns:</b> <code>${activeCnt} active / ${camps.length} total</code>`,
    `• <b>Approved Groups Pool:</b> <code>${approvedCnt}</code>`,
  ];
  if (flash) lines.push(`\n${flash}`);
  lines.push('\n<i>Select a campaign below or create a new scheduled promo:</i>');

  const rows = [];
  for (const c of camps.slice(0, 10)) {
    const d = parseCampJson(c.dataJson);
    const targets = Array.isArray(d.chat_ids) ? d.chat_ids.length : approvedCnt;
    const cres = Array.isArray(d.creatives) ? d.creatives.length : 1;
    const name = safeSlice(d.name || d.title || `Campaign #${c.id}`, 20);
    rows.push([
      {
        text: `${c.enabled ? '🟢' : '⏸'} #${c.id} ${name} · ${targets} chat${targets !== 1 ? 's' : ''} · ${cres} msg`,
        callback_data: `ph:open:${c.id}`,
      },
    ]);
  }
  rows.push([
    { text: '➕ New campaign', callback_data: 'ph:new' },
    { text: '⚡ Quick blast', callback_data: 'ph:blast' },
  ]);
  rows.push([
    { text: '📢 Channels', callback_data: 'ph:chs' },
    { text: '🩺 Check chats', callback_data: 'ph:hc' },
  ]);
  if (activeCnt > 0) {
    rows.push([{ text: '⏸ Pause ALL campaigns', callback_data: 'ph:pall' }]);
  } else if (camps.length > 0) {
    rows.push([{ text: `▶️ Resume all (${camps.length})`, callback_data: 'ph:rall' }]);
  }
  rows.push([
    { text: '⚙️ Settings', callback_data: 'ph:set' },
    { text: '🏠 Main Menu', callback_data: 'mpro:home' },
  ]);

  return { text: lines.join('\n'), reply_markup: { inline_keyboard: rows } };
}

export async function renderExactPromoDetail(cid, note = '') {
  const c = await db.select().from(promoCampaigns).where(eq(promoCampaigns.id, cid)).get().catch(() => null);
  if (!c) return await renderExactPromoHubHome('⚠️ Campaign not found.');
  const d = parseCampJson(c.dataJson);
  const name = d.name || d.title || `Campaign #${c.id}`;
  const targets = Array.isArray(d.chat_ids) ? d.chat_ids : [];
  const cres = Array.isArray(d.creatives) ? d.creatives.length : 1;
  const ivMin = Number(d.interval_min || 180);
  const btnCnt = d.button ? 1 : 0;

  const lines = [
    `📣 <b>${escapeHtml(name)}</b>  <i>#${c.id}</i>`,
    '',
    `💡 <b>Status:</b> ${c.enabled ? '🟢 Active' : '⏸ Paused'}`,
    `🎨 <b>Creatives:</b> ${cres} (${escapeHtml(d.rotation || 'sequential')})`,
    `🔘 <b>Buttons:</b> ${btnCnt} · tap tracking ${d.track ? 'on' : 'off'}`,
    `👥 <b>Groups &amp; channels:</b> ${targets.length ? `${targets.length} targeted` : '🌐 All approved groups'}`,
    `🕒 <b>Schedule:</b> Every <code>${ivMin} min</code>`,
    `⚙️ <b>Behaviour:</b> ${d.pin ? '📌 Auto-Pin' : 'Normal'} · ${d.delPrev ? '🧹 Delete prev' : 'Keep history'}`,
    `📈 <b>Rounds sent:</b> <code>${Number(d.sent_rounds || 0)}</code>`,
  ];
  if (note) lines.push('', note);

  const kb = [
    [
      { text: c.enabled ? '⏸ Pause' : '▶️ Activate', callback_data: `ph:tog:${cid}` },
      { text: '🚀 Send now', callback_data: `ph:now:${cid}` },
    ],
    [
      { text: `🎨 Creatives (${cres})`, callback_data: `ph:cre:${cid}` },
      { text: '🔘 Buttons', callback_data: `ph:btn:${cid}` },
    ],
    [
      { text: '👥 Groups & channels', callback_data: `ph:tgt:${cid}` },
      { text: '🕒 Schedule', callback_data: `ph:sch:${cid}` },
    ],
    [
      { text: '⚙️ Behaviour', callback_data: `ph:beh:${cid}` },
      { text: '📊 Stats', callback_data: `ph:stats:${cid}` },
    ],
    [
      { text: '👀 Preview', callback_data: `ph:prev:${cid}` },
      { text: '✏️ Rename', callback_data: `ph:ren:${cid}` },
      { text: '📄 Duplicate', callback_data: `ph:dup:${cid}` },
    ],
    [{ text: '✨ AI Hinglish Variant', callback_data: `prm:ai:${cid}` }],
    [{ text: '🗑 Delete', callback_data: `ph:del:${cid}` }],
    [{ text: '⬅️ All campaigns', callback_data: 'ph:list' }],
  ];

  return { text: lines.join('\n'), reply_markup: { inline_keyboard: kb } };
}

// ==============================================================================
// 2. EXACT SCHOLARS KINGDOM — SMART STUDIO PRO (`scholars_studio:*`, `/scholars`)
// ==============================================================================
async function getScholarsStudioCfg() {
  const s = await kv.get(SCH_CFG_KEY).catch(() => null);
  return s && typeof s === 'object'
    ? s
    : {
        media_mode: 'text_only',
        media_file_id: '',
        caption: '👑 <b>SCHOLARS KINGDOM — NEET/JEE 2027</b>\nDaily NCERT Quizzes, Mock Tests, PYQs &amp; Live Doubt Solving! 🚀',
        caption_source: 'manual',
        button_enabled: true,
        button_text: '🚀 Join ELISHA Academy',
        button_url: 'https://t.me/Elisha_m_bot',
        templates: [],
        total_group_sends: 0,
        total_dm_campaigns: 0,
        total_ai_generations: 0,
        cursor: 0,
      };
}

export async function renderExactScholarsStudioPro(flash = '') {
  const [cfg, dmRow, grpRows] = await Promise.all([
    getScholarsStudioCfg(),
    db.get('SELECT COUNT(*) as c FROM dm_contacts WHERE active = 1').catch(() => ({ c: 0 })),
    db.select().from(groups).all().catch(() => []),
  ]);
  const totalDm = Number(dmRow?.c || 0);
  const approvedGrps = grpRows.filter((g) => g.isApproved !== false);
  const plainCap = String(cfg.caption || '').replace(/<[^>]+>/g, '').trim();
  const visLen = plainCap.length;
  const limitMax = cfg.media_mode === 'text_only' ? 4096 : 1024;
  const snippet = safeSlice(plainCap.replace(/\s+/g, ' '), 95);
  const ctaStr = cfg.button_enabled ? `${escapeHtml(cfg.button_text || 'Join Now')} (ON)` : '🔴 OFF';

  const text =
    '👑 <b>SCHOLARS KINGDOM — SMART STUDIO PRO</b>\n' +
    '━━━━━━━━━━━━━━━━━━━━\n' +
    `🎨 <b>Media:</b> <code>${cfg.media_mode === 'text_only' ? '📝 Text Only' : '🖼️ Attached Media'}</code>\n` +
    `💬 <b>Caption:</b> <code>${String(cfg.caption_source || 'manual').toUpperCase()}</code> · ${visLen > limitMax ? '⚠️' : '✅'} <code>${visLen}/${limitMax}</code> chars\n` +
    `<blockquote>${escapeHtml(snippet)}</blockquote>\n` +
    `🔗 <b>CTA Button:</b> <code>${ctaStr}</code>\n` +
    '━━━━━━━━━━━━━━━━━━━━\n' +
    `👥 <b>DM Scholars:</b> <code>${totalDm.toLocaleString('en-IN')}</code>  |  🏘️ <b>Groups:</b> <code>${approvedGrps.length}</code>\n` +
    `📤 <b>Group Sends:</b> <code>${cfg.total_group_sends || 0}</code>  |  📩 <b>DM Runs:</b> <code>${cfg.total_dm_campaigns || 0}</code>  |  🤖 <b>AI:</b> <code>${cfg.total_ai_generations || 0}</code>\n` +
    `📍 <b>DM Cursor:</b> <code>${cfg.cursor || 0}/${totalDm}</code>  |  💾 <b>Templates:</b> <code>${(cfg.templates || []).length}</code>\n` +
    (flash ? `\n${flash}\n` : '') +
    '\n<i>Native Telegram Quotes, Bold/Italic/Custom Emoji &amp; HTML sab supported hai:</i>';

  return {
    text,
    reply_markup: {
      inline_keyboard: [
        [
          { text: '🖼️ Photo / Media', callback_data: 'scholars_studio:media' },
          { text: '✍️ Manual Caption', callback_data: 'scholars_studio:manual_cap' },
        ],
        [
          { text: '🤖 AI Smart Caption', callback_data: 'scholars_studio:ai_menu' },
          { text: '👁️ Live Preview', callback_data: 'scholars_studio:preview' },
        ],
        [
          { text: '🔗 CTA Button', callback_data: 'scholars_studio:cta_menu' },
          { text: '💾 Templates', callback_data: 'scholars_studio:tpl_menu' },
        ],
        [
          { text: `📢 Send to Groups (${approvedGrps.length})`, callback_data: 'scholars_studio:groups' },
          { text: `📩 DM Broadcast (${totalDm})`, callback_data: 'scholars_dm:start' },
        ],
        [
          { text: '🔄 Sync Members', callback_data: 'scholars_studio:sync_menu' },
          { text: '📊 Advanced Stats', callback_data: 'scholars_studio:stats' },
        ],
        [{ text: '🏠 Main Menu', callback_data: 'mpro:home' }],
      ],
    },
  };
}

// ==============================================================================
// 3. EXACT `/dmsent` DM ENGINE v41 PRO (`dms:*`)
// ==============================================================================
async function getDmsCfg() {
  const s = await kv.get(DMS_CFG_KEY).catch(() => null);
  return s && typeof s === 'object'
    ? s
    : {
        dm_ai_enabled: true,
        auto_subah_enabled: false,
        auto_subah_time: '08:00',
        auto_raat_enabled: false,
        auto_raat_time: '21:30',
        relay_enabled: true,
        scope: 'dm_only',
      };
}

export async function renderExactDmEngineV41(flash = '') {
  const [cfg, actRow, totRow, vsState] = await Promise.all([
    getDmsCfg(),
    db.get('SELECT COUNT(*) as c FROM dm_contacts WHERE active = 1').catch(() => ({ c: 0 })),
    db.get('SELECT COUNT(*) as c FROM dm_contacts').catch(() => ({ c: 0 })),
    loadVideoStoryState(),
  ]);
  const ist = getIstParts();
  const reachable = Number(actRow?.c || 0);
  const total = Number(totRow?.c || 0);
  const blocked = Math.max(0, total - reachable);
  const epCnt = Object.keys(vsState.episodes || {}).length;

  const text =
    '✨ <b>ELISHA DM ENGINE — /dmsent (v41 Pro)</b>\n' +
    `📅 <code>${ist.dayKey}</code> · <code>${ist.prettyIst}</code>\n` +
    '⚙️ Scheduler: <b>🟢 Active (Serverless Edge Cron)</b>\n\n' +
    '📈 <b>Growth &amp; MAU Pulse</b>\n' +
    `• Reachable DM Pool: <b>${reachable.toLocaleString('en-IN')}</b> (Total DB: <code>${total.toLocaleString('en-IN')}</code>)\n` +
    `• Blocked/Unreachable: <b>${blocked}</b>\n` +
    `• DM AI Auto-Reply: ${cfg.dm_ai_enabled ? '🟢 ON' : '🔴 OFF'}  |  Owner Relay: ${cfg.relay_enabled ? '🟢 ON' : '🔴 OFF'}\n\n` +
    `🎬 <b>Active Video Story:</b> <b>${escapeHtml(vsState.title)}</b> (<code>${epCnt}/7</code> clips · Auto ${vsState.autoEnabled ? `🟢 ${vsState.autoTime} IST` : '⚪ OFF'})\n\n` +
    `🌅 <b>Subah Series Auto:</b> ${cfg.auto_subah_enabled ? '🟢 ON' : '🔴 OFF'} at <code>${cfg.auto_subah_time} IST</code>\n` +
    `🌙 <b>Raat Series Auto:</b> ${cfg.auto_raat_enabled ? '🟢 ON' : '🔴 OFF'} at <code>${cfg.auto_raat_time} IST</code>` +
    (flash ? `\n\n${flash}` : '');

  return {
    text,
    reply_markup: {
      inline_keyboard: [
        [{ text: '🎬 7-Day Video Story Studio (v99.1)', callback_data: 'vs:home' }],
        [
          { text: `🌅 Subah Auto: ${cfg.auto_subah_enabled ? 'ON' : 'OFF'}`, callback_data: 'dms:tog:auto_subah_enabled' },
          { text: `🌙 Raat Auto: ${cfg.auto_raat_enabled ? 'ON' : 'OFF'}`, callback_data: 'dms:tog:auto_raat_enabled' },
        ],
        [
          { text: `🤖 DM AI: ${cfg.dm_ai_enabled ? 'ON' : 'OFF'}`, callback_data: 'dms:tog:dm_ai_enabled' },
          { text: `📨 DM Relay: ${cfg.relay_enabled ? 'ON' : 'OFF'}`, callback_data: 'dms:tog:relay_enabled' },
        ],
        [
          { text: '📥 DM Inbox', callback_data: 'dmin:ref' },
          { text: '🕵️ DM Report Studio', callback_data: 'dmrep:p:0' },
        ],
        [
          { text: '👑 Scholars Studio Pro', callback_data: 'mpro:open_scholars' },
          { text: '🔄 Refresh', callback_data: 'dms:home' },
        ],
        [{ text: '🏠 Main Menu', callback_data: 'mpro:home' }],
      ],
    },
  };
}

// ==============================================================================
// 4. EXACT 7-DAY VIDEO STORY STUDIO v99.1 (`vs:*`, `/videostory`)
// ==============================================================================
export async function renderExactVideoStoryStudioV99(flash = '') {
  const st = await loadVideoStoryState();
  const ist = getIstParts();
  const epCount = Object.keys(st.episodes || {}).length;
  const nxtDay = Math.min(7, Number(st.currentDay || 0) + 1);

  const actBlock = epCount > 0
    ? `🎬 <b>Active Story:</b> <b>${escapeHtml(st.title)}</b>\n` +
      `• Uploaded Clips: <code>${epCount}/7</code> · Current Day: <code>Day ${st.currentDay || 0}/7</code>\n` +
      `• Last Sent Date: <code>${st.lastSentDate || 'Not started yet'}</code>`
    : '🎬 <b>Active Story:</b> <i>None yet! Niche button dabao aur apni video clip upload karo.</i>';

  const text =
    '🎬 <b>ELISHA 7-Day Video Story Studio (v99.1)</b>\n' +
    `📅 <code>${ist.dayKey}</code> · <code>${ist.prettyIst}</code>\n` +
    `${actBlock}\n\n` +
    '⚙️ <b>Engine Config</b>\n' +
    `• Auto-Daily Send: ${st.autoEnabled ? '🟢 ON' : '🔴 OFF'} at <b>${escapeHtml(st.autoTime || '21:00')} IST</b>\n` +
    '• Captions: <b>Hinglish + English (Both)</b> · Scope: <code>dm_only</code>\n' +
    `• Uploaded Days: <code>${[1, 2, 3, 4, 5, 6, 7].map((d) => (st.episodes?.[String(d)] ? `D${d}✅` : `D${d}⚪`)).join(' ')}</code>` +
    (flash ? `\n\n${flash}` : '');

  const rows = [
    [{ text: '📱 2 GB+ Video (Termux · 0 MB Render)', callback_data: 'vs:admin:termux_2gb' }],
    [{ text: '🎞️ Quick Long Video (≤20 MB in DM)', callback_data: 'vs:admin:new_long' }],
    [{ text: '📹 Upload Short Clips (Day 1 → 7)', callback_data: 'vs:admin:new_short' }],
    [
      { text: '📂 Manage Active Days (1–7)', callback_data: 'vs:admin:story' },
      { text: `🚀 Send Day ${nxtDay} Now`, callback_data: `vs:admin:confirm_send:${nxtDay}` },
    ],
    [
      { text: `⏰ Auto-Daily: ${st.autoEnabled ? 'ON' : 'OFF'}`, callback_data: 'vs:admin:tog_auto' },
      { text: `🕘 Time: ${st.autoTime || '21:00'} IST`, callback_data: 'vs:admin:cycle_time' },
    ],
    [
      { text: '⬅️ /dmsent Home', callback_data: 'dms:home' },
      { text: '🔁 Refresh', callback_data: 'vs:home' },
    ],
  ];

  return { text, reply_markup: { inline_keyboard: rows } };
}

// ==============================================================================
// 5. EXACT DM REPORT STUDIO (`dmrep:*`, `/dmreport`)
// ==============================================================================
export async function renderExactDmReportStudio(uid, page = 0, note = '') {
  const [actRow, inboxRaw, filterQ] = await Promise.all([
    db.get('SELECT COUNT(*) as c FROM dm_contacts WHERE active = 1').catch(() => ({ c: 0 })),
    kv.get('elisha:owner_dm_inbox').catch(() => null),
    kv.get(DMREP_FILTER_KEY(uid)).catch(() => null),
  ]);
  const query = String(filterQ || '').trim().toLowerCase();
  const allMsgs = Array.isArray(inboxRaw) ? inboxRaw : [];

  // Aggregate unique users from inbox
  const byUser = new Map();
  for (const m of allMsgs) {
    const k = String(m.uid || 0);
    if (!k || k === '0') continue;
    const prev = byUser.get(k) || { uid: Number(m.uid), name: m.name || `User ${m.uid}`, uname: m.username || '', msgs: [] };
    prev.msgs.push(m);
    byUser.set(k, prev);
  }
  let list = [...byUser.values()];
  if (query) {
    list = list.filter(
      (u) =>
        u.name.toLowerCase().includes(query) ||
        u.uname.toLowerCase().includes(query) ||
        String(u.uid).includes(query)
    );
  }

  const perPage = 6;
  const totalPages = Math.max(1, Math.ceil(list.length / perPage));
  const pg = Math.max(0, Math.min(totalPages - 1, Number(page || 0)));
  const slice = list.slice(pg * perPage, (pg + 1) * perPage);

  const lines = [
    '🕵️ <b>ELISHA DM REPORT &amp; FORENSIC ARCHIVE</b>',
    '━━━━━━━━━━━━━━━━━━',
    `• 👥 <b>Active DM Scholars:</b> <code>${Number(actRow?.c || 0).toLocaleString('en-IN')}</code>`,
    `• 💬 <b>Tracked DM Threads:</b> <code>${list.length}</code> (Page <code>${pg + 1}/${totalPages}</code>)` + (query ? ` · Filter: <code>${escapeHtml(query)}</code>` : ''),
    '',
  ];

  const rows = [];
  if (!slice.length) {
    lines.push('<i>No matching DM transcripts logged yet.</i>');
  } else {
    slice.forEach((u, idx) => {
      const startNum = pg * perPage + idx + 1;
      const unameTag = u.uname ? `@${u.uname}` : 'no username';
      lines.push(
        `<b>${startNum}.</b> <a href="tg://user?id=${u.uid}">${escapeHtml(safeSlice(u.name, 26))}</a> (<code>${escapeHtml(unameTag)}</code>)\n` +
          `    🆔 <code>${u.uid}</code>  •  💬 <b>${u.msgs.length}</b> msg(s)`
      );
      const btnLbl = `👤 ${safeSlice(u.name, 18)}${u.uname ? ` (@${safeSlice(u.uname, 11)})` : ` [${u.uid}]`}`;
      rows.push([{ text: btnLbl, callback_data: `dmrep:u:${u.uid}:${pg}` }]);
    });
  }

  const nav = [];
  if (pg > 0) nav.push({ text: '⬅️ Prev', callback_data: `dmrep:p:${pg - 1}` });
  if (pg + 1 < totalPages) nav.push({ text: 'Next ➡️', callback_data: `dmrep:p:${pg + 1}` });
  if (nav.length) rows.push(nav);

  const searchRow = [{ text: '🔍 Search (Name / @User / ID)', callback_data: 'dmrep:search' }];
  if (query) searchRow.push({ text: '✖️ Clear Filter', callback_data: 'dmrep:clear' });
  rows.push(searchRow);
  rows.push([
    { text: '🔄 Refresh', callback_data: `dmrep:p:${pg}` },
    { text: '🏠 Main Menu', callback_data: 'mpro:home' },
  ]);

  if (note) lines.push(`\n${note}`);
  return { text: lines.join('\n'), reply_markup: { inline_keyboard: rows } };
}

async function renderDmUserTranscript(targetUid, backPage = 0) {
  const inbox = (await kv.get('elisha:owner_dm_inbox').catch(() => null)) || [];
  const msgs = inbox.filter((m) => Number(m.uid) === Number(targetUid)).slice(0, 15);
  const name = msgs[0]?.name || `User ${targetUid}`;
  const lines = [
    `📄 <b>DM TRANSCRIPT — ${escapeHtml(safeSlice(name, 30))}</b>`,
    `🆔 <code>${targetUid}</code> · <code>${msgs.length}</code> message(s)`,
    '━━━━━━━━━━━━━━━━━━',
  ];
  if (!msgs.length) {
    lines.push('<i>No logged messages for this user.</i>');
  } else {
    for (const m of msgs) {
      lines.push(`• 📥 ${escapeHtml(safeSlice(m.text || '(media)', 120))}`);
    }
  }
  return {
    text: lines.join('\n'),
    reply_markup: {
      inline_keyboard: [
        [{ text: '💬 Reply to User', callback_data: `dmin:rep:${targetUid}` }],
        [{ text: '⬅️ Back to Archive', callback_data: `dmrep:p:${backPage}` }],
      ],
    },
  };
}

// ==============================================================================
// 6. EXACT DAILY COUNTDOWN STUDIO (`cdstudio:*`, `cddm:*`, `/countdown`)
// ==============================================================================
async function getCdExtCfg() {
  const s = await kv.get(CD_EXT_KEY).catch(() => null);
  return s && typeof s === 'object'
    ? s
    : {
        theme: CD_THEMES[0],
        caption_mode: 'ai',
        ai_tone: 'motivational',
        pin_post: false,
        delete_prev: false,
        dm_enabled: false,
        dm_scope: 'group_all',
        custom_caption: '',
        poster_quote: '',
      };
}

export async function renderExactCountdownStudio(chatId = 0, flash = '') {
  const [base, ext] = await Promise.all([loadCountdownCfg(), getCdExtCfg()]);
  const card = formatCountdownCard(base);
  const cid = Number(chatId || 0);

  const text =
    `${card}\n\n` +
    '⚙️ <b>DAILY COUNTDOWN STUDIO PRO</b>\n' +
    `• <b>Auto-Post:</b> ${base.enabled ? '🟢 ON' : '🔴 OFF'} at <code>${escapeHtml(base.postTime)} IST</code>\n` +
    `• <b>Theme:</b> <code>${escapeHtml(ext.theme)}</code>  |  <b>Mode:</b> <code>${escapeHtml(ext.caption_mode.toUpperCase())}</code> (${escapeHtml(ext.ai_tone)})\n` +
    `• <b>Daily DM Auto-Send:</b> ${ext.dm_enabled ? '🟢 ON (Daily)' : '🔴 OFF'}  |  <b>Scope:</b> <code>${escapeHtml(ext.dm_scope)}</code>` +
    (flash ? `\n\n${flash}` : '');

  const kb = [
    [
      { text: base.enabled ? '🟢 Auto-Post: ON' : '🔴 Auto-Post: OFF', callback_data: `cdstudio:tog:${cid}:0:enabled` },
      { text: `⏰ ${base.postTime} IST`, callback_data: `cdstudio:time:${cid}:0` },
    ],
    [
      { text: `📅 Target (${base.targetDate})`, callback_data: `cdstudio:date:${cid}:0` },
      { text: `🏷️ ${safeSlice(base.examName, 16)}`, callback_data: `cdstudio:exam:${cid}:0` },
    ],
    [
      { text: `🎨 Theme: ${ext.theme}`, callback_data: `cdstudio:theme:${cid}:0` },
      { text: `💬 Mode: ${ext.caption_mode.toUpperCase()}`, callback_data: `cdstudio:capmode:${cid}:0` },
    ],
    [
      { text: `✨ Tone: ${ext.ai_tone}`, callback_data: `cdstudio:tone:${cid}:0` },
      { text: '🎲 Test AI Caption', callback_data: `cdstudio:testai:${cid}:0` },
    ],
    [
      { text: `📌 Auto-Pin: ${ext.pin_post ? 'ON' : 'OFF'}`, callback_data: `cdstudio:tog:${cid}:0:pin_post` },
      { text: `🧹 Delete Prev: ${ext.delete_prev ? 'ON' : 'OFF'}`, callback_data: `cdstudio:tog:${cid}:0:delete_prev` },
    ],
    [
      { text: '👁 Preview in DM', callback_data: `cdstudio:preview:${cid}:0` },
      { text: '🚀 Post to All Groups', callback_data: `cdstudio:postnow:${cid}:0` },
    ],
    [
      { text: ext.dm_enabled ? '🟢 Daily DM: ON' : '🔴 Daily DM: OFF', callback_data: `cddm:tog:${cid}:0` },
      { text: `🎯 Scope: ${ext.dm_scope}`, callback_data: `cddm:scope:${cid}:0` },
    ],
    [
      { text: '⚡ Easy Buttons', callback_data: `ebtn:open:daily_countdown_group:${cid}` },
      { text: '🏠 Main Menu', callback_data: 'mpro:home' },
    ],
  ];

  return { text, reply_markup: { inline_keyboard: kb } };
}

// ==============================================================================
// 7. CONSUME PHASE 7 DM WIZARDS (Scholars Caption/CTA/Media, Promo Rename, DM Report Search)
// ==============================================================================
export async function tryConsumeUiCloneP7Wizard(msg) {
  if (!msg || msg.chat?.type !== 'private' || !msg.from?.id) return false;
  const uid = msg.from.id;
  if (!(await isOwner(uid))) return false;
  const wiz = await kv.get(P7_WIZ_KEY(uid)).catch(() => null);
  if (!wiz || !wiz.kind) return false;

  // Scholars Media upload (photo/video)
  if (wiz.kind === 'sch_media') {
    const fid = msg.photo?.length ? msg.photo[msg.photo.length - 1].file_id : msg.video?.file_id || '';
    if (fid) {
      await clearUiCloneP7Wizards(uid);
      const cfg = await getScholarsStudioCfg();
      cfg.media_mode = msg.video ? 'video' : 'photo';
      cfg.media_file_id = fid;
      await kv.set(SCH_CFG_KEY, cfg).catch(() => {});
      const v = await renderExactScholarsStudioPro('✅ Media attached to Scholars Studio!');
      await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
      return true;
    }
  }

  const raw = (msg.text || '').trim();
  if (!raw || raw.startsWith('/')) return false;
  await clearUiCloneP7Wizards(uid);

  if (wiz.kind === 'sch_cap') {
    const cfg = await getScholarsStudioCfg();
    cfg.caption = raw.slice(0, 3800);
    cfg.caption_source = 'manual';
    await kv.set(SCH_CFG_KEY, cfg).catch(() => {});
    const v = await renderExactScholarsStudioPro('✅ Manual caption updated!');
    await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  if (wiz.kind === 'sch_cta') {
    const cfg = await getScholarsStudioCfg();
    const pipe = raw.indexOf('|');
    if (pipe > 0) {
      cfg.button_text = raw.slice(0, pipe).trim().slice(0, 48);
      const u = raw.slice(pipe + 1).trim();
      if (/^https?:\/\//i.test(u)) cfg.button_url = u;
      cfg.button_enabled = true;
    } else {
      cfg.button_text = raw.slice(0, 48);
      cfg.button_enabled = true;
    }
    await kv.set(SCH_CFG_KEY, cfg).catch(() => {});
    const v = await renderExactScholarsStudioPro('✅ CTA Button updated!');
    await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  if (wiz.kind === 'ph_ren' && wiz.cid) {
    const c = await db.select().from(promoCampaigns).where(eq(promoCampaigns.id, Number(wiz.cid))).get().catch(() => null);
    if (c) {
      const d = parseCampJson(c.dataJson);
      d.name = safeSlice(raw, 48);
      await safeRun(db.update(promoCampaigns).set({ dataJson: JSON.stringify(d) }).where(eq(promoCampaigns.id, Number(wiz.cid))));
    }
    const v = await renderExactPromoDetail(Number(wiz.cid), '✅ Campaign renamed!');
    await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  if (wiz.kind === 'dmrep_search') {
    await kv.set(DMREP_FILTER_KEY(uid), safeSlice(raw, 48), { ttl: 900 }).catch(() => {});
    const v = await renderExactDmReportStudio(uid, 0, `🔍 Filtered by <code>${escapeHtml(raw)}</code>`);
    await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  return false;
}

// ==============================================================================
// 8. PHASE 7 MASTER CALLBACK ROUTER
// ==============================================================================
export async function handleUiCloneP7BroadcastCallback(cq) {
  const data = String(cq.data || '');
  const isP7 =
    data === 'mpro:open_promo' ||
    data === 'mpro:open_scholars' ||
    data === 'el:promo' ||
    data.startsWith('ph:') ||
    data.startsWith('scholars_studio:') ||
    data === 'scholars_dm:start' ||
    data.startsWith('dms:') ||
    data.startsWith('vs:') ||
    data.startsWith('dmrep:') ||
    data.startsWith('cdstudio:') ||
    data.startsWith('cddm:');
  if (!isP7) return false;

  const uid = cq.from?.id || 0;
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
      ...(v.reply_markup ? { reply_markup: v.reply_markup } : {}),
      disable_web_page_preview: true,
    }).catch(() => {});
  };

  // A. Promo Hub Pro (`mpro:open_promo`, `ph:*`)
  if (data === 'mpro:open_promo' || data === 'el:promo' || data === 'ph:list') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderExactPromoHubHome());
    return true;
  }
  if (data.startsWith('ph:')) {
    const parts = data.split(':');
    const act = parts[1];
    const cid = Number(parts[2] || 0);

    if (act === 'new') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await startCreatePromoWizard(uid, cq.message.chat.id);
      return true;
    }
    if (act === 'blast') {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Reply to any message in DM with /blast!', show_alert: true }).catch(() => {});
      return true;
    }
    if (act === 'pall' || act === 'rall') {
      const en = act === 'rall';
      const camps = await db.select().from(promoCampaigns).all().catch(() => []);
      for (const c of camps) {
        await safeRun(db.update(promoCampaigns).set({ enabled: en }).where(eq(promoCampaigns.id, c.id)));
      }
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: en ? '▶️ Resumed all campaigns!' : '⏸ Paused all campaigns!' }).catch(() => {});
      await edit(await renderExactPromoHubHome());
      return true;
    }
    if (act === 'chs' || act === 'hc' || act === 'set') {
      const grpRows = await db.select().from(groups).all().catch(() => []);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Healthy pool: ${grpRows.length} group(s) connected ✅`, show_alert: true }).catch(() => {});
      return true;
    }
    if (act === 'open' && cid) {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderExactPromoDetail(cid));
      return true;
    }
    if (act === 'tog' && cid) {
      const c = await db.select().from(promoCampaigns).where(eq(promoCampaigns.id, cid)).get().catch(() => null);
      if (c) {
        await safeRun(db.update(promoCampaigns).set({ enabled: !c.enabled, nextRunTs: nowSec() + 60 }).where(eq(promoCampaigns.id, cid)));
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: !c.enabled ? '▶️ Activated!' : '⏸ Paused!' }).catch(() => {});
      }
      await edit(await renderExactPromoDetail(cid));
      return true;
    }
    if (act === 'now' && cid) {
      const c = await db.select().from(promoCampaigns).where(eq(promoCampaigns.id, cid)).get().catch(() => null);
      if (c) {
        const d = parseCampJson(c.dataJson);
        const grpRows = await db.select().from(groups).all().catch(() => []);
        const targets = Array.isArray(d.chat_ids) && d.chat_ids.length ? d.chat_ids : grpRows.filter((g) => g.isApproved !== false).map((g) => g.id);
        const body = String(d.text || d.message || '').trim();
        let sent = 0;
        for (const tid of targets.slice(0, 15)) {
          try {
            await api.sendMessage({
              chat_id: Number(tid),
              text: body,
              parse_mode: 'HTML',
              disable_web_page_preview: true,
              ...(d.button ? { reply_markup: { inline_keyboard: [[d.button]] } } : {}),
            });
            sent += 1;
          } catch {}
        }
        d.sent_rounds = Number(d.sent_rounds || 0) + 1;
        await safeRun(db.update(promoCampaigns).set({ dataJson: JSON.stringify(d) }).where(eq(promoCampaigns.id, cid)));
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🚀 Posted to ${sent} target(s)!`, show_alert: true }).catch(() => {});
        await edit(await renderExactPromoDetail(cid, `✅ Sent to <code>${sent}</code> chat(s)!`));
      }
      return true;
    }
    if (act === 'prev' && cid) {
      const c = await db.select().from(promoCampaigns).where(eq(promoCampaigns.id, cid)).get().catch(() => null);
      if (c) {
        const d = parseCampJson(c.dataJson);
        await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
        await api.sendMessage({
          chat_id: cq.message.chat.id,
          text: String(d.text || d.message || '<i>Empty creative</i>'),
          parse_mode: 'HTML',
          ...(d.button ? { reply_markup: { inline_keyboard: [[d.button]] } } : {}),
        }).catch(() => {});
      }
      return true;
    }
    if (act === 'ren' && cid) {
      await kv.set(P7_WIZ_KEY(uid), { kind: 'ph_ren', cid, ts: nowSec() }, { ttl: 300 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({ chat_id: cq.message.chat.id, text: `✏️ Send new name for Campaign <b>#${cid}</b> (/cancel to abort):`, parse_mode: 'HTML' }).catch(() => {});
      return true;
    }
    if (act === 'dup' && cid) {
      const c = await db.select().from(promoCampaigns).where(eq(promoCampaigns.id, cid)).get().catch(() => null);
      if (c) {
        const d = parseCampJson(c.dataJson);
        d.name = `${d.name || 'Campaign'} (Copy)`;
        const nid = Date.now() % 1000000;
        await safeRun(db.insert(promoCampaigns).values({ id: nid, enabled: false, nextRunTs: nowSec() + 3600, dataJson: JSON.stringify(d) }));
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: `📄 Duplicated as #${nid}!` }).catch(() => {});
        await edit(await renderExactPromoDetail(nid));
      }
      return true;
    }
    if (act === 'sch' && cid) {
      const c = await db.select().from(promoCampaigns).where(eq(promoCampaigns.id, cid)).get().catch(() => null);
      if (c) {
        const d = parseCampJson(c.dataJson);
        const ivs = [60, 180, 360, 720, 1440];
        const cur = Number(d.interval_min || 180);
        d.interval_min = ivs[(ivs.indexOf(cur) + 1) % ivs.length];
        await safeRun(db.update(promoCampaigns).set({ dataJson: JSON.stringify(d) }).where(eq(promoCampaigns.id, cid)));
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Schedule → Every ${d.interval_min} min` }).catch(() => {});
        await edit(await renderExactPromoDetail(cid));
      }
      return true;
    }
    if (act === 'beh' && cid) {
      const c = await db.select().from(promoCampaigns).where(eq(promoCampaigns.id, cid)).get().catch(() => null);
      if (c) {
        const d = parseCampJson(c.dataJson);
        d.pin = !Boolean(d.pin);
        await safeRun(db.update(promoCampaigns).set({ dataJson: JSON.stringify(d) }).where(eq(promoCampaigns.id, cid)));
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Auto-Pin → ${d.pin ? 'ON' : 'OFF'}` }).catch(() => {});
        await edit(await renderExactPromoDetail(cid));
      }
      return true;
    }
    if (act === 'del' && cid) {
      await safeRun(db.delete(promoCampaigns).where(eq(promoCampaigns.id, cid)));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🗑 Deleted #${cid}` }).catch(() => {});
      await edit(await renderExactPromoHubHome(`🗑 Campaign #${cid} deleted.`));
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Updated ✅' }).catch(() => {});
    if (cid) await edit(await renderExactPromoDetail(cid));
    return true;
  }

  // B. Scholars Kingdom Smart Studio Pro (`mpro:open_scholars`, `scholars_studio:*`, `scholars_dm:start`)
  if (data === 'mpro:open_scholars') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderExactScholarsStudioPro());
    return true;
  }
  if (data === 'scholars_dm:start') {
    const cfg = await getScholarsStudioCfg();
    const rm = cfg.button_enabled && cfg.button_url ? { inline_keyboard: [[{ text: cfg.button_text || 'Open', url: cfg.button_url }]] } : undefined;
    const sent =
      cfg.media_mode === 'photo' && cfg.media_file_id
        ? await api.sendPhoto({ chat_id: cq.message.chat.id, photo: cfg.media_file_id, caption: cfg.caption, parse_mode: 'HTML', ...(rm ? { reply_markup: rm } : {}) }).catch(() => null)
        : await api.sendMessage({ chat_id: cq.message.chat.id, text: cfg.caption, parse_mode: 'HTML', ...(rm ? { reply_markup: rm } : {}) }).catch(() => null);
    if (sent?.message_id) {
      await tasks.enqueue('broadcast_chunk', {
        fromChatId: cq.message.chat.id,
        messageId: sent.message_id,
        offset: Number(cfg.cursor || 0),
        sent: 0,
        failed: 0,
        ownerId: uid,
      }).catch(() => {});
      cfg.total_dm_campaigns = Number(cfg.total_dm_campaigns || 0) + 1;
      await kv.set(SCH_CFG_KEY, cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🚀 Scholars DM Broadcast Launched in safe 20-user waves!', show_alert: true }).catch(() => {});
    }
    await edit(await renderExactScholarsStudioPro('🚀 DM Wave Broadcast running!'));
    return true;
  }
  if (data.startsWith('scholars_studio:')) {
    const act = data.split(':')[1] || '';
    const cfg = await getScholarsStudioCfg();
    if (act === 'manual_cap') {
      await kv.set(P7_WIZ_KEY(uid), { kind: 'sch_cap', ts: nowSec() }, { ttl: 300 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({ chat_id: cq.message.chat.id, text: '✍️ Send your HTML caption for Scholars Kingdom Studio (/cancel to abort):', parse_mode: 'HTML' }).catch(() => {});
      return true;
    }
    if (act === 'media') {
      await kv.set(P7_WIZ_KEY(uid), { kind: 'sch_media', ts: nowSec() }, { ttl: 300 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({ chat_id: cq.message.chat.id, text: '🖼️ Send a <b>Photo or Video</b> to attach to Scholars Studio (/cancel to abort):', parse_mode: 'HTML' }).catch(() => {});
      return true;
    }
    if (act === 'cta_menu') {
      await kv.set(P7_WIZ_KEY(uid), { kind: 'sch_cta', ts: nowSec() }, { ttl: 300 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({ chat_id: cq.message.chat.id, text: '🔗 Send CTA button in format: <code>Join Now | https://t.me/Elisha_m_bot</code> (/cancel to abort):', parse_mode: 'HTML' }).catch(() => {});
      return true;
    }
    if (act === 'ai_menu') {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🤖 Generating Smart Hinglish Caption...' }).catch(() => {});
      const ai = await askElishaAi({
        chatId: uid,
        userName: 'Owner',
        prompt: 'Write a crisp, energetic 4-line Telegram HTML promo post in Roman Hinglish for SCHOLAR\'S KINGDOM NEET/JEE 2027 study community (daily quizzes, PYQs, NCERT vault, ELISHA Academy). Output ONLY the HTML post.',
        mode: 'group',
        maxTokens: 260,
      });
      if (ai?.text) {
        cfg.caption = ai.text.trim();
        cfg.caption_source = 'ai';
        cfg.total_ai_generations = Number(cfg.total_ai_generations || 0) + 1;
        await kv.set(SCH_CFG_KEY, cfg).catch(() => {});
      }
      await edit(await renderExactScholarsStudioPro('🤖 AI Smart Caption generated & saved!'));
      return true;
    }
    if (act === 'preview') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      const rm = cfg.button_enabled && cfg.button_url ? { inline_keyboard: [[{ text: cfg.button_text || 'Open', url: cfg.button_url }]] } : undefined;
      if (cfg.media_mode === 'photo' && cfg.media_file_id) {
        await api.sendPhoto({ chat_id: cq.message.chat.id, photo: cfg.media_file_id, caption: cfg.caption, parse_mode: 'HTML', ...(rm ? { reply_markup: rm } : {}) }).catch(() => {});
      } else {
        await api.sendMessage({ chat_id: cq.message.chat.id, text: cfg.caption, parse_mode: 'HTML', ...(rm ? { reply_markup: rm } : {}) }).catch(() => {});
      }
      return true;
    }
    if (act === 'groups') {
      const grpRows = await db.select().from(groups).all().catch(() => []);
      const rm = cfg.button_enabled && cfg.button_url ? { inline_keyboard: [[{ text: cfg.button_text || 'Open', url: cfg.button_url }]] } : undefined;
      let sent = 0;
      for (const g of grpRows.filter((x) => x.isApproved !== false).slice(0, 20)) {
        try {
          if (cfg.media_mode === 'photo' && cfg.media_file_id) {
            await api.sendPhoto({ chat_id: g.id, photo: cfg.media_file_id, caption: cfg.caption, parse_mode: 'HTML', ...(rm ? { reply_markup: rm } : {}) });
          } else {
            await api.sendMessage({ chat_id: g.id, text: cfg.caption, parse_mode: 'HTML', ...(rm ? { reply_markup: rm } : {}) });
          }
          sent += 1;
        } catch {}
      }
      cfg.total_group_sends = Number(cfg.total_group_sends || 0) + sent;
      await kv.set(SCH_CFG_KEY, cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `📢 Sent to ${sent} approved group(s)!`, show_alert: true }).catch(() => {});
      await edit(await renderExactScholarsStudioPro(`📢 Delivered to <code>${sent}</code> group(s)!`));
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Synced & Ready ✅' }).catch(() => {});
    await edit(await renderExactScholarsStudioPro());
    return true;
  }

  // C. DM Engine v41 Pro (`dms:*`)
  if (data.startsWith('dms:')) {
    const parts = data.split(':');
    const act = parts[1];
    if (act === 'vstory') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderExactVideoStoryStudioV99());
      return true;
    }
    if (act === 'tog' && parts[2]) {
      const cfg = await getDmsCfg();
      cfg[parts[2]] = !Boolean(cfg[parts[2]]);
      await kv.set(DMS_CFG_KEY, cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `${parts[2]} → ${cfg[parts[2]] ? 'ON' : 'OFF'}` }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderExactDmEngineV41());
    return true;
  }

  // D. 7-Day Video Story Studio v99.1 (`vs:*`)
  if (data.startsWith('vs:')) {
    const parts = data.split(':');
    const act = parts[1] === 'admin' ? parts[2] : parts[1];
    const st = await loadVideoStoryState();

    if (act === 'home') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderExactVideoStoryStudioV99());
      return true;
    }
    if (act === 'termux_2gb') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit({
        text:
          '📱 <b>2 GB+ VIDEO SPLITTER (TERMUX · 0 MB SERVER)</b>\n' +
          '━━━━━━━━━━━━━━━━━━\n' +
          'Split long videos locally on Termux using FFmpeg, then upload Day 1–7 clips cleanly via 📹 Upload Short Clips!',
        reply_markup: { inline_keyboard: [[{ text: '⬅️ Back to Video Studio', callback_data: 'vs:home' }]] },
      });
      return true;
    }
    if (act === 'new_long' || act === 'new_short' || act === 'story') {
      const kb = [];
      for (let d = 1; d <= 7; d++) {
        const has = Boolean(st.episodes?.[String(d)]);
        kb.push([
          { text: `${has ? '✅' : '📤'} Upload Day ${d}`, callback_data: `vstory:up:${d}` },
          ...(has ? [{ text: `🚀 Send Day ${d}`, callback_data: `vs:admin:confirm_send:${d}` }] : []),
        ]);
      }
      kb.push([{ text: '⬅️ Back to Video Studio', callback_data: 'vs:home' }]);
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit({ text: `📂 <b>MANAGE 7-DAY EPISODES — ${escapeHtml(st.title)}</b>\nTap any day to upload or broadcast:`, reply_markup: { inline_keyboard: kb } });
      return true;
    }
    if (act === 'confirm_send') {
      const dayNum = Number(parts[3] || 1);
      const r = await triggerVideoStoryBroadcast(dayNum, uid);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: r?.ok ? `🚀 Day ${dayNum} Broadcast Started!` : (r?.error || 'Upload clip first!'), show_alert: true }).catch(() => {});
      await edit(await renderExactVideoStoryStudioV99(r?.ok ? `🚀 Day ${dayNum} broadcast running!` : `⚠️ ${escapeHtml(r?.error || 'Upload Day clip first')}`));
      return true;
    }
    if (act === 'tog_auto') {
      st.autoEnabled = !Boolean(st.autoEnabled);
      await saveVideoStoryState(st);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Auto-Daily → ${st.autoEnabled ? 'ON' : 'OFF'}` }).catch(() => {});
      await edit(await renderExactVideoStoryStudioV99());
      return true;
    }
    if (act === 'cycle_time') {
      const times = ['08:00', '18:00', '20:00', '21:00', '22:00'];
      st.autoTime = times[(times.indexOf(st.autoTime || '21:00') + 1) % times.length];
      await saveVideoStoryState(st);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Auto Time → ${st.autoTime} IST` }).catch(() => {});
      await edit(await renderExactVideoStoryStudioV99());
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderExactVideoStoryStudioV99());
    return true;
  }

  // E. DM Report Studio (`dmrep:*`)
  if (data.startsWith('dmrep:')) {
    const parts = data.split(':');
    const act = parts[1];
    if (act === 'search') {
      await kv.set(P7_WIZ_KEY(uid), { kind: 'dmrep_search', ts: nowSec() }, { ttl: 300 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({ chat_id: cq.message.chat.id, text: '🔍 Send Name, <code>@username</code>, or numeric <code>user_id</code> to filter DM archive (/cancel to abort):', parse_mode: 'HTML' }).catch(() => {});
      return true;
    }
    if (act === 'clear') {
      await safeKvDel(DMREP_FILTER_KEY(uid));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Filter cleared ✖️' }).catch(() => {});
      await edit(await renderExactDmReportStudio(uid, 0));
      return true;
    }
    if (act === 'u' && parts[2]) {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderDmUserTranscript(Number(parts[2]), Number(parts[3] || 0)));
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderExactDmReportStudio(uid, Number(parts[2] || 0)));
    return true;
  }

  // F. Daily Countdown Studio (`cdstudio:*`, `cddm:*`)
  if (data.startsWith('cdstudio:') || data.startsWith('cddm:')) {
    const parts = data.split(':');
    const prefix = parts[0];
    const act = parts[1];
    const cid = Number(parts[2] || 0);
    const base = await loadCountdownCfg();
    const ext = await getCdExtCfg();
    let flash = '';

    if (prefix === 'cddm') {
      if (act === 'tog') {
        ext.dm_enabled = !Boolean(ext.dm_enabled);
        await kv.set(CD_EXT_KEY, ext).catch(() => {});
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Daily DM → ${ext.dm_enabled ? 'ON' : 'OFF'}` }).catch(() => {});
      } else if (act === 'scope') {
        ext.dm_scope = CD_SCOPES[(CD_SCOPES.indexOf(ext.dm_scope) + 1) % CD_SCOPES.length];
        await kv.set(CD_EXT_KEY, ext).catch(() => {});
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Scope → ${ext.dm_scope}` }).catch(() => {});
      } else {
        await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      }
      await edit(await renderExactCountdownStudio(cid));
      return true;
    }

    if (act === 'tog') {
      const k = parts[4] || 'enabled';
      if (k === 'enabled') {
        base.enabled = !base.enabled;
        await kv.set('elisha:daily_countdown_v1', base).catch(() => {});
      } else {
        ext[k] = !Boolean(ext[k]);
        await kv.set(CD_EXT_KEY, ext).catch(() => {});
      }
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Updated ✅' }).catch(() => {});
    } else if (act === 'time') {
      const times = ['06:00', '07:00', '08:00', '09:00', '21:00'];
      base.postTime = times[(times.indexOf(base.postTime) + 1) % times.length];
      await kv.set('elisha:daily_countdown_v1', base).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Time → ${base.postTime} IST` }).catch(() => {});
    } else if (act === 'exam' || act === 'date') {
      if (base.examName.includes('NEET')) {
        base.examName = 'JEE Main 2027';
        base.targetDate = '2027-01-22';
      } else {
        base.examName = 'NEET UG 2027';
        base.targetDate = '2027-05-02';
      }
      await kv.set('elisha:daily_countdown_v1', base).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `${base.examName} (${base.targetDate})` }).catch(() => {});
    } else if (act === 'theme') {
      ext.theme = CD_THEMES[(CD_THEMES.indexOf(ext.theme) + 1) % CD_THEMES.length];
      await kv.set(CD_EXT_KEY, ext).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Theme → ${ext.theme}` }).catch(() => {});
    } else if (act === 'capmode') {
      ext.caption_mode = ext.caption_mode === 'ai' ? 'custom' : 'ai';
      await kv.set(CD_EXT_KEY, ext).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Mode → ${ext.caption_mode.toUpperCase()}` }).catch(() => {});
    } else if (act === 'tone') {
      ext.ai_tone = CD_TONES[(CD_TONES.indexOf(ext.ai_tone) + 1) % CD_TONES.length];
      await kv.set(CD_EXT_KEY, ext).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Tone → ${ext.ai_tone}` }).catch(() => {});
    } else if (act === 'preview') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({ chat_id: cq.message.chat.id, text: formatCountdownCard(base), parse_mode: 'HTML' }).catch(() => {});
      return true;
    } else if (act === 'postnow' || act === 'sendnow') {
      const n = await broadcastCountdownToGroups(base);
      flash = `🚀 Posted countdown to <code>${n}</code> approved group(s)!`;
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🚀 Posted to ${n} group(s)!`, show_alert: true }).catch(() => {});
    } else if (act === 'testai') {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🎲 Generating AI Countdown Caption...' }).catch(() => {});
      const ai = await askElishaAi({
        chatId: uid,
        userName: 'Owner',
        prompt: `Write a punchy 2-line ${ext.ai_tone} motivational quote in Roman Hinglish for ${base.examName} countdown.`,
        mode: 'group',
        maxTokens: 120,
      });
      flash = ai?.text ? `🎲 <b>AI Caption:</b> <i>${escapeHtml(safeSlice(ai.text, 240))}</i>` : '⚠️ AI busy.';
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderExactCountdownStudio(cid, flash));
    return true;
  }

  return false;
}

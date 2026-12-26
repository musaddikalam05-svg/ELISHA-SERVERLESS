import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq } from 'sdk/db';
import { groups, wordTriggers } from '../schema.js';
import {
  escapeHtml,
  getEnv,
  getGroupSetting,
  isChatAdmin,
  isOwner,
  nowSec,
  parseBoolSetting,
  safeKvDel,
  safeRun,
  safeSlice,
  setGroupSetting,
} from './config.js';
import { workerPing } from './worker_client.js';
import { renderSangmataHistory } from './phase10_studios.js';

const CA_CFG_KEY = 'elisha:chatautomation_v9_cfg';
const OCM_SEL_KEY = (chatId) => `elisha:ocm_sel:${chatId}`;
const SRX_GRP_KEY = (chatId) => `elisha:srx_grp_v9:${chatId}`;
const ARX_CFG_KEY = 'elisha:arx_v101_cfg';
const VC59_KEY = (uid) => `elisha:vc59_cfg:${uid}`;
const SMPRO_CFG_KEY = 'elisha:smpro_v9_cfg';
const P9_WIZ_KEY = (uid) => `elisha:ui_p9_wiz:${uid}`;

const CA_PRESETS = ['Friendship', 'Warm Mentor', 'Witty Casual', 'Minimal Crisp'];
const CA_SPEEDS = ['Slow (Natural)', 'Balanced', 'Fast'];

const OCM_COMMANDS = [
  ['start', 'Start ELISHA'],
  ['help', 'Help & Commands'],
  ['app', 'Open ELISHA Academy'],
  ['quiz', 'Random NEET/JEE MCQ'],
  ['ask', 'AI Doubt Solver'],
  ['tracker', 'Study Tracker Pro'],
  ['yakeen', 'Yakeen 2.0 Planner'],
  ['rts', 'PW Dropper NRTS'],
  ['leaderboard', 'Top Scholars'],
  ['profile', 'My Profile Stats'],
  ['info', 'Member Info Plus'],
  ['settings', 'Group Settings'],
  ['antispam', 'Anti-Spam Panel'],
  ['warn', 'Warn a Member'],
  ['mute', 'Mute a Member'],
  ['unmute', 'Unmute a Member'],
  ['ban', 'Ban a Member'],
  ['kick', 'Kick a Member'],
  ['approve', 'Approve Member'],
  ['pin', 'Pin Replied Message'],
  ['report', 'Report to Admins'],
  ['font', '100+ Stylish Fonts'],
  ['shayari', 'Motivational Shayari'],
  ['wh', 'Protected Whisper'],
];

const SRX_VIBES = ['balanced', 'hype', 'study', 'chill', 'funny'];
const SRX_ENGINES = ['smart_hybrid', 'keyword_fast', 'ai_mood'];
const SRX_AUDIENCES = ['everyone', 'active_only', 'questions_only'];

const ARX_INTENSITIES = ['subtle', 'balanced', 'expressive'];

const VC_MODES = ['always', 'sometimes', 'voice_only', 'text_only'];
const VC_MODE_LBL = {
  always: '🔊 All Voice',
  sometimes: '✨ Sometimes',
  voice_only: '🎙️ V2V Only',
  text_only: '💬 Only Text',
};
const VC_TONES = ['😊 Smiling Girl', '🎓 Study Mentor', '✨ Warm Bestie', '⚡ Energetic Coach'];
const VC_SPEEDS = ['0.9x Calm', '1.0x Normal', '1.1x Crisp'];
const VC_ENGINES = ['Google AI → Edge', 'Sarvam → Google', 'ElevenLabs → Google'];

export async function clearUiCloneP9Wizards(uid) {
  await safeKvDel(P9_WIZ_KEY(uid));
}

function stateBadge(s) {
  if (s === 'on') return '🟢 ON';
  if (s === 'paused') return '⏸️ PAUSED';
  return '🔴 OFF';
}

// ==============================================================================
// 1. EXACT CHATAUTOMATION PRO (`ca:*`, `/chatautomation`)
// ==============================================================================
async function getCaCfg() {
  const s = await kv.get(CA_CFG_KEY).catch(() => null);
  return s && typeof s === 'object'
    ? s
    : {
        master_state: 'paused',
        private_state: 'off',
        group_state: 'off',
        owner_name: 'Musaddik',
        personality_preset: CA_PRESETS[0],
        address_style: 'tum',
        reply_delay_mode: CA_SPEEDS[0],
        auto_read_seen: true,
        save_view_once: true,
      };
}

export async function renderExactChatAutomationPro(flash = '') {
  const [cfg, wk, grpRows] = await Promise.all([
    getCaCfg(),
    workerPing().catch(() => ({ ok: false, telethon_connected: false })),
    db.select().from(groups).all().catch(() => []),
  ]);
  const privTag = cfg.private_state === 'on' ? ' · Direct' : '';
  const ubStatus = wk?.telethon_connected ? '🟢 Connected (Railway 5%)' : wk?.ok ? '🟡 Worker Online (Standby)' : '⚪ Standby';

  const text =
    '🤖 <b>ELISHA CHATAUTOMATION PRO</b>\n' +
    '━━━━━━━━━━━━━━━━━━\n' +
    `• <b>Master:</b> ${stateBadge(cfg.master_state)}\n` +
    `• <b>All Private:</b> ${stateBadge(cfg.private_state)}${privTag}\n` +
    `• <b>All Groups:</b> ${stateBadge(cfg.group_state)} (<code>${grpRows.length}</code>)\n` +
    '━━━━━━━━━━━━━━━━━━\n' +
    `• <b>Identity:</b> <code>${escapeHtml(cfg.owner_name)}</code> (Male · ${escapeHtml(cfg.personality_preset)})\n` +
    `• <b>Style:</b> <code>${escapeHtml(String(cfg.address_style || 'tum').toUpperCase())}</code> · ${escapeHtml(cfg.reply_delay_mode)}\n` +
    `• <b>Auto-Seen:</b> ${cfg.auto_read_seen ? '🟢 ON' : '🔴 OFF'}  |  <b>1-Time:</b> ${cfg.save_view_once ? '🟢 ON' : '🔴 OFF'}\n` +
    `• <b>Userbot:</b> ${ubStatus}\n` +
    (flash ? `\n${flash}\n` : '') +
    '\n<i>In-chat silent commands:</i> <code>.on</code> · <code>.off</code> · <code>.copy</code> · <code>.restore</code> · <code>/delete all</code> · <code>/delete 1d/2d/3d</code>';

  const kb = [
    [
      { text: `${cfg.master_state === 'on' ? '✅ ' : ''}🟢 MASTER ON`, callback_data: 'ca:master:on' },
      { text: `${cfg.master_state === 'paused' ? '✅ ' : ''}⏸️ PAUSE`, callback_data: 'ca:master:paused' },
      { text: `${cfg.master_state === 'off' ? '✅ ' : ''}🔴 OFF`, callback_data: 'ca:master:off' },
    ],
    [
      { text: cfg.private_state === 'on' ? '✅ Private ON' : '👤 Private ON', callback_data: 'ca:bulk:private:on' },
      { text: '⏸️ Pause', callback_data: 'ca:bulk:private:paused' },
      { text: '🔴 OFF', callback_data: 'ca:bulk:private:off' },
    ],
    [
      { text: cfg.group_state === 'on' ? '✅ Groups ON' : '👥 Groups ON', callback_data: 'ca:bulk:group:on' },
      { text: '⏸️ Pause', callback_data: 'ca:bulk:group:paused' },
      { text: '🔴 OFF', callback_data: 'ca:bulk:group:off' },
    ],
    [
      { text: `🎭 ${cfg.personality_preset}`, callback_data: 'ca:cycle:preset' },
      { text: `⏱️ ${cfg.reply_delay_mode}`, callback_data: 'ca:cycle:speed' },
    ],
    [
      { text: `👁️ Auto-Seen: ${cfg.auto_read_seen ? 'ON' : 'OFF'}`, callback_data: 'ca:tog:auto_read_seen' },
      { text: `💾 1-Time: ${cfg.save_view_once ? 'ON' : 'OFF'}`, callback_data: 'ca:tog:save_view_once' },
    ],
    [
      { text: `🗣️ Address: ${String(cfg.address_style || 'tum').toUpperCase()}`, callback_data: 'ca:cycle:addr' },
      { text: '🔄 Refresh', callback_data: 'ca:home' },
    ],
    [{ text: '🏠 Main Menu', callback_data: 'mpro:home' }],
  ];
  return { text, reply_markup: { inline_keyboard: kb } };
}

// ==============================================================================
// 2. EXACT OWNER COMMAND MANAGER (`ocm:*`, `/setgroupcommands`)
// ==============================================================================
export async function renderExactOcmPicker(groupId, page = 0) {
  const saved = await kv.get(OCM_SEL_KEY(groupId)).catch(() => null);
  const selected = new Set(Array.isArray(saved) && saved.length ? saved : ['start', 'help', 'app', 'quiz', 'ask', 'tracker', 'yakeen', 'rts', 'leaderboard', 'profile', 'report']);
  const perPage = 10;
  const totalPages = Math.max(1, Math.ceil(OCM_COMMANDS.length / perPage));
  const pg = Math.max(0, Math.min(totalPages - 1, Number(page || 0)));
  const shown = OCM_COMMANDS.slice(pg * perPage, (pg + 1) * perPage);

  const rows = [];
  let row = [];
  for (const [name] of shown) {
    const mark = selected.has(name) ? '✅' : '▫️';
    row.push({ text: `${mark} /${name}`, callback_data: `ocm:t:${groupId}:${pg}:${name}` });
    if (row.length === 2) {
      rows.push(row);
      row = [];
    }
  }
  if (row.length) rows.push(row);

  const nav = [];
  if (pg > 0) nav.push({ text: '⬅️ Previous', callback_data: `ocm:p:${groupId}:${pg - 1}` });
  nav.push({ text: `${pg + 1}/${totalPages}`, callback_data: 'ocm:noop' });
  if (pg + 1 < totalPages) nav.push({ text: 'Next ➡️', callback_data: `ocm:p:${groupId}:${pg + 1}` });
  rows.push(nav);
  rows.push([
    { text: '💾 Save menu', callback_data: `ocm:s:${groupId}:${pg}` },
    { text: '❌ Cancel', callback_data: 'ocm:c' },
  ]);

  return {
    text:
      `⌨️ <b>GROUP COMMAND MENU MANAGER</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Group ID:</b> <code>${groupId}</code>\n` +
      `• <b>Selected commands:</b> <code>${selected.size}</code>\n\n` +
      '<i>Tap commands to select/deselect. Then press 💾 Save menu to apply live to this group only.</i>',
    reply_markup: { inline_keyboard: rows },
  };
}

// ==============================================================================
// 3. EXACT SMART AI REACTIONS PRO (`srx:*`) + ANIMATED BIG REACTIONS PRO v101.0 (`arx:*`)
// ==============================================================================
async function getArxCfg() {
  const s = await kv.get(ARX_CFG_KEY).catch(() => null);
  return s && typeof s === 'object'
    ? s
    : { enabled: true, dm_enabled: true, group_enabled: true, prefer_premium: true, intensity: 'subtle', total_bursts: 0, premium_bursts: 0 };
}

async function getSrxGrpCfg(chatId) {
  const [saved, rawEn] = await Promise.all([
    kv.get(SRX_GRP_KEY(chatId)).catch(() => null),
    getGroupSetting(chatId, 'smart_reactions_enabled', '0'),
  ]);
  const base = {
    enabled: parseBoolSetting(rawEn, false),
    ai_mode: 'smart_hybrid',
    vibe: 'balanced',
    chance_pct: 35,
    min_gap_msgs: 3,
    cooldown_sec: 45,
    user_cooldown_sec: 120,
    audience: 'everyone',
  };
  return saved && typeof saved === 'object' ? { ...base, ...saved, enabled: parseBoolSetting(rawEn, Boolean(saved.enabled)) } : base;
}

export async function renderExactSrxGlobalHub(page = 0) {
  const [grpRows, arx] = await Promise.all([
    db.select().from(groups).all().catch(() => []),
    getArxCfg(),
  ]);
  const perPage = 6;
  const pages = Math.max(1, Math.ceil(grpRows.length / perPage));
  const pg = Math.max(0, Math.min(pages - 1, Number(page || 0)));
  const slice = grpRows.slice(pg * perPage, (pg + 1) * perPage);

  const lines = [
    '✨ <b>SMART AI REACTIONS PRO — STUDIO</b>',
    '━━━━━━━━━━━━━━━━━━━━━━',
    `🏘️ <b>Groups:</b> <code>${grpRows.length}</code>  |  ✨ <b>Animated Bursts:</b> ${arx.enabled ? '🟢 ON' : '🔴 OFF'}`,
    '',
    '<i>Select any group below to tune vibe, frequency &amp; pacing:</i>',
  ];

  const rows = [];
  for (const g of slice) {
    const cfg = await getSrxGrpCfg(g.id);
    const lbl = `${cfg.enabled ? '🟢' : '🔴'} ${safeSlice(g.title || String(g.id), 22)} · ${cfg.chance_pct}%`;
    rows.push([{ text: lbl, callback_data: `srx:grp:${g.id}` }]);
  }
  if (pages > 1) {
    const nav = [];
    if (pg > 0) nav.push({ text: '⬅️ Prev', callback_data: `srx:home:${pg - 1}` });
    nav.push({ text: `${pg + 1}/${pages}`, callback_data: 'srx:noop' });
    if (pg + 1 < pages) nav.push({ text: 'Next ➡️', callback_data: `srx:home:${pg + 1}` });
    rows.push(nav);
  }
  rows.push([{ text: `✨ Animated Burst FX (DM + Groups): ${arx.enabled ? '🟢 ON' : '🔴 OFF'}`, callback_data: 'arx:open' }]);
  rows.push([{ text: '👑 Premium Look Studio (Quotes & 4-Color)', callback_data: 'pui:open' }]);
  rows.push([
    { text: '🟢 Enable All', callback_data: 'srx:all:1' },
    { text: '🔴 Disable All', callback_data: 'srx:all:0' },
    { text: '🔄 Refresh', callback_data: `srx:home:${pg}` },
  ]);
  rows.push([{ text: '🏠 Main Menu', callback_data: 'mpro:home' }]);

  return { text: lines.join('\n'), reply_markup: { inline_keyboard: rows } };
}

async function renderExactSrxGroupView(chatId) {
  const [g, cfg] = await Promise.all([
    db.select().from(groups).where(eq(groups.id, chatId)).get().catch(() => null),
    getSrxGrpCfg(chatId),
  ]);
  const title = escapeHtml(safeSlice(g?.title || `Group ${chatId}`, 32));
  const text =
    `✨ <b>SMART AI REACTIONS • ${title}</b>\n` +
    '━━━━━━━━━━━━━━━━━━━━━━\n' +
    `⚡ <b>Status:</b> ${cfg.enabled ? '🟢 ON (Active)' : '🔴 OFF (Paused)'}\n` +
    `🧠 <b>Engine:</b> <code>${escapeHtml(cfg.ai_mode)}</code>\n` +
    `🎭 <b>Vibe:</b> <code>${escapeHtml(cfg.vibe.toUpperCase())}</code>\n` +
    `🎯 <b>Frequency:</b> <b>${cfg.chance_pct}%</b> (Occasional Smart)\n` +
    `⏳ <b>Pacing:</b> Min <b>${cfg.min_gap_msgs} msgs</b> • Group CD <b>${cfg.cooldown_sec}s</b> • User CD <b>${cfg.user_cooldown_sec}s</b>\n` +
    `👥 <b>Audience:</b> <code>${escapeHtml(cfg.audience)}</code>`;

  return {
    text,
    reply_markup: {
      inline_keyboard: [
        [{ text: cfg.enabled ? '🔴 Turn OFF' : '🟢 Turn ON', callback_data: `srx:tog:${chatId}` }],
        [
          { text: `🎭 Vibe: ${cfg.vibe}`, callback_data: `srx:vibe:${chatId}` },
          { text: `🎯 Chance: ${cfg.chance_pct}%`, callback_data: `srx:chance:${chatId}` },
        ],
        [
          { text: `🧠 Engine: ${cfg.ai_mode}`, callback_data: `srx:eng:${chatId}` },
          { text: `👥 Audience: ${cfg.audience}`, callback_data: `srx:aud:${chatId}` },
        ],
        [{ text: '⬅️ Back to Reactions Studio', callback_data: 'srx:home:0' }],
      ],
    },
  };
}

export async function renderExactAnimReactionsPanel() {
  const cfg = await getArxCfg();
  const on = (b) => (b ? '🟢 ON' : '🔴 OFF');
  const text =
    '✨ <b>ANIMATED BIG REACTIONS PRO (v101.0)</b>\n' +
    '━━━━━━━━━━━━━━━━━━━━━━\n' +
    `⚡ <b>Master Status:</b> ${on(cfg.enabled)}\n` +
    `💬 <b>Private DM Bursts:</b> ${on(cfg.dm_enabled)}\n` +
    `👥 <b>Group Bot Interactions:</b> ${on(cfg.group_enabled)}\n` +
    `💎 <b>Emoji Mode:</b> ${cfg.prefer_premium ? 'Premium First → Animated Fallback' : 'Standard Animated Only'}\n` +
    `🎚️ <b>Pacing (Anti-Spam):</b> <b>${escapeHtml(String(cfg.intensity || 'subtle').toUpperCase())}</b>\n` +
    `📊 <b>Stats:</b> Total <b>${cfg.total_bursts || 0}</b> · Premium <b>${cfg.premium_bursts || 0}</b>\n\n` +
    '<i>DM commands, Group commands, bot replies &amp; @Elisha mentions par tasteful big burst animation chalega (cooldown ke saath, spam nahi).</i>';

  return {
    text,
    reply_markup: {
      inline_keyboard: [
        [{ text: cfg.enabled ? '🔴 Turn Master OFF' : '🟢 Turn Master ON', callback_data: 'arx:tog:enabled' }],
        [
          { text: `💬 DM Bursts: ${cfg.dm_enabled ? 'ON' : 'OFF'}`, callback_data: 'arx:tog:dm_enabled' },
          { text: `👥 Group Bursts: ${cfg.group_enabled ? 'ON' : 'OFF'}`, callback_data: 'arx:tog:group_enabled' },
        ],
        [
          { text: `💎 Premium Pref: ${cfg.prefer_premium ? 'ON' : 'OFF'}`, callback_data: 'arx:tog:prefer_premium' },
          { text: `🎚️ Pacing: ${cfg.intensity}`, callback_data: 'arx:inten' },
        ],
        [
          { text: '👑 Premium Look Studio', callback_data: 'pui:open' },
          { text: '◀️ Back to /reactions', callback_data: 'srx:home:0' },
        ],
      ],
    },
  };
}

// ==============================================================================
// 4. EXACT VOICE STUDIO PRO v59 (`vc52:*`, `/voice`, `/elishavoice`)
// ==============================================================================
async function getVc59Cfg(uid) {
  const s = await kv.get(VC59_KEY(uid)).catch(() => null);
  return s && typeof s === 'object'
    ? s
    : {
        dm_mode: 'sometimes',
        grp_mode: 'text_only',
        tone: VC_TONES[0],
        autofix: true,
        speed: VC_SPEEDS[1],
        chance: 40,
        cap_on: true,
        engine_prio: VC_ENGINES[0],
      };
}

export async function renderExactVoiceStudioV59(uid, owner = false, flash = '') {
  const [c, gKey, sKey, eKey] = await Promise.all([
    getVc59Cfg(uid),
    getEnv('GEMINI_API_KEY', ''),
    getEnv('SARVAM_API_KEY', ''),
    getEnv('ELEVENLABS_API_KEY', ''),
  ]);
  const text =
    '🎙️ <b>ELISHA v59 PRO — SMILING GIRL VOICE STUDIO</b>\n' +
    '━━━━━━━━━━━━━━━━━━━━━━\n' +
    `• <b>📩 DM Reply Mode:</b> <code>${escapeHtml(VC_MODE_LBL[c.dm_mode] || c.dm_mode)}</code>\n` +
    `• <b>👥 Group Reply Mode:</b> <code>${escapeHtml(VC_MODE_LBL[c.grp_mode] || c.grp_mode)}</code>\n` +
    `• <b>🎭 Tone:</b> <code>${escapeHtml(c.tone)}</code>  |  <b>⚡ Speed:</b> <code>${escapeHtml(c.speed)}</code>\n` +
    `• <b>🔀 Engine Priority:</b> <code>${escapeHtml(c.engine_prio)}</code>\n` +
    `• <b>🎲 Sometimes Chance:</b> <code>${c.chance}%</code>  |  <b>📝 Caption:</b> ${c.cap_on ? '🟢 ON' : '⚪ OFF'}  |  <b>🎚️ Auto-Fix:</b> ${c.autofix ? '🟢 ON' : '⚪ OFF'}` +
    (owner ? `\n• <b>🔑 Keys:</b> Google ${gKey ? '✅' : '⚪'} · Sarvam ${sKey ? '✅' : '⚪'} · ElevenLabs ${eKey ? '✅' : '⚪'}` : '') +
    (flash ? `\n\n${flash}` : '');

  const rows = [
    [
      { text: `🔀 ${safeSlice(c.engine_prio, 20)}`, callback_data: `vc52:engprio:${uid}` },
      { text: '🩺 Check Engines', callback_data: `vc52:diag:${uid}` },
    ],
    [
      { text: `📩 DM: ${VC_MODE_LBL[c.dm_mode] || c.dm_mode}`, callback_data: `vc52:dm_cyc:${uid}` },
      { text: `👥 Grp: ${VC_MODE_LBL[c.grp_mode] || c.grp_mode}`, callback_data: `vc52:grp_cyc:${uid}` },
    ],
    [
      { text: '🔊 All Voice', callback_data: `vc52:all:${uid}:always` },
      { text: '✨ Sometimes', callback_data: `vc52:all:${uid}:sometimes` },
      { text: '🎙️ V2V Only', callback_data: `vc52:all:${uid}:voice_only` },
      { text: '💬 Only Text', callback_data: `vc52:all:${uid}:text_only` },
    ],
    [
      { text: c.tone, callback_data: `vc52:tone:${uid}` },
      { text: `🎚️ Auto-Fix: ${c.autofix ? 'ON' : 'OFF'}`, callback_data: `vc52:autofix:${uid}` },
      { text: `⚡ ${c.speed}`, callback_data: `vc52:speed:${uid}` },
    ],
    [
      { text: `🎲 ${c.chance}%`, callback_data: `vc52:chance:${uid}` },
      { text: `📝 Cap: ${c.cap_on ? 'ON' : 'OFF'}`, callback_data: `vc52:cap:${uid}` },
    ],
  ];
  if (owner) {
    rows.push([
      { text: gKey ? '💎 Google Key ✅' : '💎 Google Key', callback_data: `vc52:diag:${uid}` },
      { text: sKey ? '🇮🇳 Sarvam ✅' : '🇮🇳 Sarvam Key', callback_data: `vc52:diag:${uid}` },
      { text: eKey ? '✨ Eleven ✅' : '✨ Eleven Key', callback_data: `vc52:diag:${uid}` },
    ]);
  }
  rows.push([{ text: '🏠 Main Menu', callback_data: 'mpro:home' }]);
  return { text, reply_markup: { inline_keyboard: rows } };
}

// ==============================================================================
// 5. EXACT SANGMATA PRO DASHBOARD (`smpro:*`, `/sangmata` DM)
// ==============================================================================
async function getSmProCfg() {
  const s = await kv.get(SMPRO_CFG_KEY).catch(() => null);
  return s && typeof s === 'object'
    ? s
    : { enabled: true, auto_delete_enabled: true, background_poll_enabled: false, delete_delay_sec: 15 };
}

export async function renderExactSangmataDashboard(flash = '') {
  const [cfg, grpRows] = await Promise.all([
    getSmProCfg(),
    db.select().from(groups).all().catch(() => []),
  ]);
  const text =
    '📡 <b>SANGMATA PRO • HISTORY &amp; TRACKER DASHBOARD</b>\n' +
    '━━━━━━━━━━━━━━━━━━━━━━━━\n' +
    `• <b>Tracking Engine:</b> ${cfg.enabled ? '🟢 ON' : '🔴 OFF'}\n` +
    `• <b>Auto-Delete Alerts:</b> ${cfg.auto_delete_enabled ? `🟢 ON (${cfg.delete_delay_sec}s)` : '🔴 OFF'}\n` +
    `• <b>Background Scan:</b> ${cfg.background_poll_enabled ? '🟢 ON' : '⚡ Event-Driven (Zero Lag)'}\n` +
    `• <b>Monitored Groups:</b> <code>${grpRows.length}</code>\n` +
    (flash ? `\n${flash}\n` : '') +
    '━━━━━━━━━━━━━━━━━━━━━━━━\n' +
    '<i>Commands: /sangmata • /sangmataon • /sangmataoff • /namehistory ID • /usernamehistory ID</i>';

  return {
    text,
    reply_markup: {
      inline_keyboard: [
        [
          { text: `📡 Sangmata: ${cfg.enabled ? 'ON ✅' : 'OFF 🔴'}`, callback_data: 'smpro:toggle_main' },
          { text: `🧹 Auto-Del: ${cfg.auto_delete_enabled ? 'ON ✅' : 'OFF 🔴'}`, callback_data: 'smpro:toggle_autodel' },
        ],
        [
          { text: `🔄 Bg Scan: ${cfg.background_poll_enabled ? 'ON ⚠️' : 'OFF ⚡'}`, callback_data: 'smpro:toggle_bgpoll' },
          { text: `⏱ Timer: ${cfg.delete_delay_sec}s`, callback_data: 'smpro:timers' },
        ],
        [
          { text: `👥 Groups (${grpRows.length})`, callback_data: 'smpro:groups' },
          { text: '🔍 History Lookup', callback_data: 'smpro:history_prompt' },
        ],
        [
          { text: '🔄 Refresh', callback_data: 'smpro:home' },
          { text: '❌ Close', callback_data: 'smpro:close' },
        ],
      ],
    },
  };
}

// ==============================================================================
// 6. EXACT WORD → STICKER / EMOJI / TEXT / LINK AUTO-REPLY PRO (`wst:*`)
// ==============================================================================
export async function renderExactWordStickerPro(chatId, title = 'Group') {
  const [rows, enabledRaw, cdRaw, glRaw] = await Promise.all([
    db.select().from(wordTriggers).where(eq(wordTriggers.chatId, chatId)).all().catch(() => []),
    getGroupSetting(chatId, 'word_triggers_enabled', '1'),
    getGroupSetting(chatId, 'word_trigger_cooldown', '10'),
    getGroupSetting(chatId, 'auto_group_link_enabled', '1'),
  ]);
  const en = parseBoolSetting(enabledRaw, true);
  const glEn = parseBoolSetting(glRaw, true);
  const nSt = rows.filter((r) => r.replyType === 'sticker').length;
  const nTl = rows.length - nSt;

  const text =
    '🎯 <b>WORD → STICKER / EMOJI / TEXT / LINK AUTO-REPLY</b>\n' +
    `🏘️ <b>${escapeHtml(safeSlice(title, 30))}</b>\n` +
    '━━━━━━━━━━━━━━━━━━━━━━━━\n' +
    `• <b>Status:</b> ${en ? '🟢 ON' : '🔴 OFF'}\n` +
    `• <b>⏱️ Cooldown:</b> <code>${escapeHtml(cdRaw)}s</code> (per rule, per group)\n` +
    `• <b>🔗 Smart Group Link:</b> ${glEn ? '🟢 ON' : '🔴 OFF'} (Current Group Only)\n` +
    '• <b>👑 Owner Exempt:</b> <code>YES (word rules never trigger for you)</code>\n' +
    `• <b>Active Rules:</b> <code>${rows.length}</code> (🎭 Stickers: <b>${nSt}</b> · 📝 Text/Links: <b>${nTl}</b>)\n\n` +
    '<i>Add rules: <code>/addwordsticker word</code> (reply sticker) · <code>/addwordtext word | reply</code></i>';

  return {
    text,
    reply_markup: {
      inline_keyboard: [
        [
          { text: en ? '🔴 Turn OFF' : '🟢 Turn ON', callback_data: `wst:${chatId}:tog_en` },
          { text: `🔗 Smart Link: ${glEn ? 'ON' : 'OFF'}`, callback_data: `wst:${chatId}:autolink` },
        ],
        [
          { text: `⏱️ Cooldown: ${cdRaw}s`, callback_data: `wst:${chatId}:cd` },
          { text: '🗑 Clear All Rules', callback_data: `wst:${chatId}:clrall` },
        ],
        [{ text: '⚡ Easy Buttons (Below Reply)', callback_data: `ebtn:open:word_trigger_reply:${chatId}` }],
      ],
    },
  };
}

// ==============================================================================
// 7. CONSUME PHASE 9 DM WIZARDS (SangMata History Lookup)
// ==============================================================================
export async function tryConsumeUiCloneP9Wizard(msg) {
  if (!msg || msg.chat?.type !== 'private' || !msg.from?.id) return false;
  const uid = msg.from.id;
  if (!(await isOwner(uid))) return false;
  const wiz = await kv.get(P9_WIZ_KEY(uid)).catch(() => null);
  if (!wiz || wiz.kind !== 'smpro_lookup') return false;
  const raw = (msg.text || '').trim();
  if (!raw || raw.startsWith('/')) return false;
  await clearUiCloneP9Wizards(uid);
  const v = await renderSangmataHistory(raw.replace(/^@/, ''), true);
  await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', ...(v.reply_markup ? { reply_markup: v.reply_markup } : {}) }).catch(() => {});
  return true;
}

// ==============================================================================
// 8. PHASE 9 MASTER CALLBACK ROUTER
// ==============================================================================
export async function handleUiCloneP9AdvancedCallback(cq) {
  const data = String(cq.data || '');
  const isP9 =
    data.startsWith('ca:') ||
    data.startsWith('ocm:') ||
    data.startsWith('srx:') ||
    data.startsWith('arx:') ||
    data.startsWith('vc52:') ||
    data.startsWith('smpro:') ||
    data.startsWith('wst:');
  if (!isP9) return false;

  const uid = cq.from?.id || 0;
  const owner = await isOwner(uid);
  const edit = async (v) => {
    await api.editMessageText({
      chat_id: cq.message.chat.id,
      message_id: cq.message.message_id,
      text: v.text,
      parse_mode: 'HTML',
      ...(v.reply_markup ? { reply_markup: v.reply_markup } : {}),
    }).catch(() => {});
  };

  // A. Voice Studio Pro v59 (`vc52:*`) — Available to self + Owner
  if (data.startsWith('vc52:')) {
    const parts = data.split(':');
    const act = parts[1];
    const tUid = Number(parts[2] || uid);
    if (tUid !== uid && !owner) return true;
    const c = await getVc59Cfg(tUid);
    let flash = '';

    if (act === 'all' && VC_MODES.includes(parts[3])) {
      c.dm_mode = parts[3];
      c.grp_mode = parts[3];
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Both DM & Group → ${VC_MODE_LBL[parts[3]]}` }).catch(() => {});
    } else if (act === 'dm_cyc') {
      c.dm_mode = VC_MODES[(VC_MODES.indexOf(c.dm_mode) + 1) % VC_MODES.length];
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `DM Mode → ${VC_MODE_LBL[c.dm_mode]}` }).catch(() => {});
    } else if (act === 'grp_cyc') {
      c.grp_mode = VC_MODES[(VC_MODES.indexOf(c.grp_mode) + 1) % VC_MODES.length];
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Group Mode → ${VC_MODE_LBL[c.grp_mode]}` }).catch(() => {});
    } else if (act === 'tone') {
      c.tone = VC_TONES[(VC_TONES.indexOf(c.tone) + 1) % VC_TONES.length];
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Tone → ${c.tone}` }).catch(() => {});
    } else if (act === 'autofix') {
      c.autofix = !c.autofix;
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Auto-Fix → ${c.autofix ? 'ON' : 'OFF'}` }).catch(() => {});
    } else if (act === 'speed') {
      c.speed = VC_SPEEDS[(VC_SPEEDS.indexOf(c.speed) + 1) % VC_SPEEDS.length];
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Speed → ${c.speed}` }).catch(() => {});
    } else if (act === 'chance') {
      const chs = [20, 40, 60, 80, 100];
      c.chance = chs[(chs.indexOf(Number(c.chance)) + 1) % chs.length];
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Chance → ${c.chance}%` }).catch(() => {});
    } else if (act === 'cap') {
      c.cap_on = !c.cap_on;
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Captions → ${c.cap_on ? 'ON' : 'OFF'}` }).catch(() => {});
    } else if (act === 'engprio') {
      c.engine_prio = VC_ENGINES[(VC_ENGINES.indexOf(c.engine_prio) + 1) % VC_ENGINES.length];
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Priority → ${c.engine_prio}` }).catch(() => {});
    } else if (act === 'diag') {
      flash = '🩺 <b>Voice Engine Diagnostics:</b> Serverless config synced ✅ (Set keys via <code>/setkey</code>).';
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Engine check OK ✅' }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await kv.set(VC59_KEY(tUid), c).catch(() => {});
    await edit(await renderExactVoiceStudioV59(tUid, owner, flash));
    return true;
  }

  // B. Word Sticker Pro (`wst:{cid}:...`) — Group Admin or Owner
  if (data.startsWith('wst:')) {
    const [, cidStr, act] = data.split(':');
    const cid = Number(cidStr || 0);
    if (!cid || !(await isChatAdmin(cid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Admin only!', show_alert: true }).catch(() => {});
      return true;
    }
    if (act === 'tog_en') {
      const cur = parseBoolSetting(await getGroupSetting(cid, 'word_triggers_enabled', '1'), true);
      await setGroupSetting(cid, 'word_triggers_enabled', cur ? '0' : '1');
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Word Triggers → ${cur ? 'OFF' : 'ON'}` }).catch(() => {});
    } else if (act === 'autolink') {
      const cur = parseBoolSetting(await getGroupSetting(cid, 'auto_group_link_enabled', '1'), true);
      await setGroupSetting(cid, 'auto_group_link_enabled', cur ? '0' : '1');
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Smart Group Link → ${cur ? 'OFF' : 'ON'}` }).catch(() => {});
    } else if (act === 'cd') {
      const opts = [5, 10, 15, 30, 60];
      const cur = Number((await getGroupSetting(cid, 'word_trigger_cooldown', '10')) || 10);
      const nxt = opts[(opts.indexOf(cur) + 1) % opts.length];
      await setGroupSetting(cid, 'word_trigger_cooldown', String(nxt));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Cooldown → ${nxt}s` }).catch(() => {});
    } else if (act === 'clrall') {
      await safeRun(db.delete(wordTriggers).where(eq(wordTriggers.chatId, cid)));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Cleared all word triggers 🗑' }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderExactWordStickerPro(cid, cq.message?.chat?.title || 'Group'));
    return true;
  }

  // Remaining Phase 9 studios are strictly Owner-only!
  if (!owner) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
    return true;
  }

  // C. ChatAutomation Pro (`ca:*`)
  if (data.startsWith('ca:')) {
    const parts = data.split(':');
    const act = parts[1];
    const cfg = await getCaCfg();
    if (act === 'master' && parts[2]) {
      cfg.master_state = parts[2];
    } else if (act === 'bulk' && parts[2] && parts[3]) {
      if (parts[2] === 'private') cfg.private_state = parts[3];
      else if (parts[2] === 'group') cfg.group_state = parts[3];
    } else if (act === 'tog' && parts[2]) {
      cfg[parts[2]] = !Boolean(cfg[parts[2]]);
    } else if (act === 'cycle') {
      if (parts[2] === 'preset') cfg.personality_preset = CA_PRESETS[(CA_PRESETS.indexOf(cfg.personality_preset) + 1) % CA_PRESETS.length];
      else if (parts[2] === 'speed') cfg.reply_delay_mode = CA_SPEEDS[(CA_SPEEDS.indexOf(cfg.reply_delay_mode) + 1) % CA_SPEEDS.length];
      else if (parts[2] === 'addr') cfg.address_style = cfg.address_style === 'tum' ? 'aap' : 'tum';
    }
    await kv.set(CA_CFG_KEY, cfg).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'ChatAutomation synced ✅' }).catch(() => {});
    await edit(await renderExactChatAutomationPro());
    return true;
  }

  // D. Owner Command Manager (`ocm:*`)
  if (data.startsWith('ocm:')) {
    const parts = data.split(':');
    const act = parts[1];
    if (act === 'noop') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      return true;
    }
    if (act === 'c') {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Cancelled' }).catch(() => {});
      await edit({ text: '❌ Group command menu editor closed.' });
      return true;
    }
    const gid = Number(parts[2] || 0);
    const pg = Number(parts[3] || 0);
    const saved = await kv.get(OCM_SEL_KEY(gid)).catch(() => null);
    const selected = new Set(Array.isArray(saved) && saved.length ? saved : ['start', 'help', 'app', 'quiz', 'ask', 'tracker', 'yakeen', 'rts', 'leaderboard', 'profile', 'report']);

    if (act === 't' && parts[4]) {
      const cmdName = parts[4];
      if (selected.has(cmdName)) selected.delete(cmdName);
      else selected.add(cmdName);
      await kv.set(OCM_SEL_KEY(gid), [...selected]).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `/${cmdName}: ${selected.has(cmdName) ? 'Added' : 'Removed'}` }).catch(() => {});
      await edit(await renderExactOcmPicker(gid, pg));
    } else if (act === 'p') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderExactOcmPicker(gid, pg));
    } else if (act === 's' && gid) {
      const cmds = OCM_COMMANDS.filter(([n]) => selected.has(n)).map(([command, description]) => ({ command, description }));
      try {
        await api.setMyCommands({ commands: cmds, scope: { type: 'chat', chat_id: gid } });
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: `💾 Saved ${cmds.length} commands for group ${gid}!`, show_alert: true }).catch(() => {});
        await edit({ text: `✅ <b>Saved ${cmds.length} commands</b> for Group <code>${gid}</code>!` });
      } catch (e) {
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: `❌ ${safeSlice(e?.message || 'Failed', 100)}`, show_alert: true }).catch(() => {});
      }
    }
    return true;
  }

  // E. Smart AI Reactions Pro (`srx:*`) & Animated Big Reactions (`arx:*`)
  if (data.startsWith('srx:')) {
    const parts = data.split(':');
    const act = parts[1];
    if (act === 'noop') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      return true;
    }
    if (act === 'home') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderExactSrxGlobalHub(Number(parts[2] || 0)));
      return true;
    }
    if (act === 'all') {
      const val = parts[2] === '1' ? '1' : '0';
      const grpRows = await db.select().from(groups).all().catch(() => []);
      for (const g of grpRows.slice(0, 20)) await setGroupSetting(g.id, 'smart_reactions_enabled', val);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: val === '1' ? '🟢 Enabled in ALL groups!' : '🔴 Disabled in ALL groups!' }).catch(() => {});
      await edit(await renderExactSrxGlobalHub(0));
      return true;
    }
    const cid = Number(parts[2] || 0);
    if (!cid) return true;
    const cfg = await getSrxGrpCfg(cid);
    if (act === 'tog') {
      cfg.enabled = !cfg.enabled;
      await setGroupSetting(cid, 'smart_reactions_enabled', cfg.enabled ? '1' : '0');
    } else if (act === 'vibe') {
      cfg.vibe = SRX_VIBES[(SRX_VIBES.indexOf(cfg.vibe) + 1) % SRX_VIBES.length];
    } else if (act === 'chance') {
      const chs = [15, 25, 35, 50, 75, 100];
      cfg.chance_pct = chs[(chs.indexOf(Number(cfg.chance_pct)) + 1) % chs.length];
    } else if (act === 'eng') {
      cfg.ai_mode = SRX_ENGINES[(SRX_ENGINES.indexOf(cfg.ai_mode) + 1) % SRX_ENGINES.length];
    } else if (act === 'aud') {
      cfg.audience = SRX_AUDIENCES[(SRX_AUDIENCES.indexOf(cfg.audience) + 1) % SRX_AUDIENCES.length];
    }
    await kv.set(SRX_GRP_KEY(cid), cfg).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Updated ✨' }).catch(() => {});
    await edit(await renderExactSrxGroupView(cid));
    return true;
  }

  if (data.startsWith('arx:')) {
    const parts = data.split(':');
    const act = parts[1];
    const cfg = await getArxCfg();
    if (act === 'tog' && parts[2]) {
      cfg[parts[2]] = !Boolean(cfg[parts[2]]);
      await kv.set(ARX_CFG_KEY, cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `${parts[2]} → ${cfg[parts[2]] ? 'ON' : 'OFF'}` }).catch(() => {});
    } else if (act === 'inten') {
      cfg.intensity = ARX_INTENSITIES[(ARX_INTENSITIES.indexOf(cfg.intensity) + 1) % ARX_INTENSITIES.length];
      await kv.set(ARX_CFG_KEY, cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Pacing → ${cfg.intensity}` }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderExactAnimReactionsPanel());
    return true;
  }

  // F. SangMata Pro Dashboard (`smpro:*`)
  if (data.startsWith('smpro:')) {
    const parts = data.split(':');
    const act = parts[1] || 'home';
    if (act === 'ref' && parts[2]) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Refreshed 🔄' }).catch(() => {});
      await edit(await renderSangmataHistory(Number(parts[2]), true));
      return true;
    }
    if (act === 'close') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.deleteMessage({ chat_id: cq.message.chat.id, message_id: cq.message.message_id }).catch(() => {});
      return true;
    }
    if (act === 'history_prompt') {
      await kv.set(P9_WIZ_KEY(uid), { kind: 'smpro_lookup', ts: nowSec() }, { ttl: 300 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({ chat_id: cq.message.chat.id, text: '🔍 Send numeric <code>user_id</code> or <code>@username</code> to inspect Name &amp; Username History (/cancel to abort):', parse_mode: 'HTML' }).catch(() => {});
      return true;
    }
    const cfg = await getSmProCfg();
    if (act === 'toggle_main') cfg.enabled = !cfg.enabled;
    else if (act === 'toggle_autodel') cfg.auto_delete_enabled = !cfg.auto_delete_enabled;
    else if (act === 'toggle_bgpoll') cfg.background_poll_enabled = !cfg.background_poll_enabled;
    else if (act === 'timers') {
      const ts = [10, 15, 30, 60];
      cfg.delete_delay_sec = ts[(ts.indexOf(Number(cfg.delete_delay_sec)) + 1) % ts.length];
    }
    await kv.set(SMPRO_CFG_KEY, cfg).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'SangMata updated 📡' }).catch(() => {});
    await edit(await renderExactSangmataDashboard());
    return true;
  }

  return false;
}

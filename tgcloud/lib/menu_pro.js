import { readMenuQuizTelemetry } from './menu_telemetry.js';
import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq } from 'sdk/db';
import {
  groups,
  dmContacts,
  allDayQuizConfigs,
  promoCampaigns,
  totalSilenceSettings,
  bioLinkSettings,
  memberStickerSettings,
} from '../schema.js';
import {
  escapeHtml,
  getEnv,
  getIstParts,
  isOwner,
  PRIMARY_OWNER_ID,
} from './config.js';
import { getQbSummary } from './quiz_engine.js';
import { workerPing } from './worker_client.js';
import { buildMarkupFromButtons, getSlotOverride } from './easy_buttons.js';

export const DEFAULT_START_TEXT = "🎓 𓆩 𝑾𝑬𝑳𝑪𝑶𝑴𝑬 𝑻𝑶 𝑬𝑳𝑰𝑺𝑯𝑨 𝑸𝑼𝑰𝒁 𝑩𝑶𝑻 𓆪 ⭐️\n\n━━━━━━━━━━━━━━━━━━━━\n\n🌟 𝒀𝒐𝒖𝒓 𝑲𝒏𝒐𝒘𝒍𝒆𝒅𝒈𝒆. 𝒀𝒐𝒖𝒓 𝑪𝒉𝒂𝒍𝒍𝒆𝒏𝒈𝒆. 𝒀𝒐𝒖𝒓 𝑽𝒊𝒄𝒕𝒐𝒓𝒚. 🏆\n\n👋 𝑾𝒆𝒍𝒄𝒐𝒎𝒆, {first_name}!\n\nReady to test your knowledge and level up your preparation? Let's get started! 🚀\n\n╭───────「 🔖 」\n│  𝑾𝑯𝑨𝑻 𝒀𝑶𝑼 𝑪𝑨𝑵 𝑫𝑶\n╰━━━━━━━━━━━━━━\n\n📝 ➤ 𝑪𝒓𝒆𝒂𝒕𝒆 & 𝑴𝒂𝒏𝒂𝒈𝒆 𝑸𝒖𝒊𝒛𝒛𝒆𝒔\n\n⚡️ ➤ 𝑷𝒂𝒓𝒕𝒊𝒄𝒊𝒑𝒂𝒕𝒆 𝒊𝒏 𝑳𝒊𝒗𝒆 𝑸𝒖𝒊𝒛𝒛𝒆𝒔\n\n🏆 ➤ 𝑪𝒐𝒎𝒑𝒆𝒕𝒆 𝒐𝒏 𝒕𝒉𝒆 𝑳𝒆𝒂𝒅𝒆𝒓𝒃𝒐𝒂𝒓𝒅\n\n📊 ➤ 𝑻𝒓𝒂𝒄𝒌 𝒀𝒐𝒖𝒓 𝑷𝒆𝒓𝒇𝒐𝒓𝒎𝒂𝒏𝒄𝒆 & 𝑺𝒕𝒂𝒕𝒊𝒔𝒕𝒊𝒄𝒔\n\n🗓 ➤ 𝑺𝒄𝒉𝒆𝒅𝒖𝒍𝒆 𝑼𝒑𝒄𝒐𝒎𝒊𝒏𝒈 𝑸𝒖𝒊𝒛𝒛𝒆𝒔\n\n━━━━━━━━━━━━━━━━━━━━\n\n❤️‍🔥 𝑳𝒆𝒂𝒓𝒏. 𝑷𝒓𝒂𝒄𝒕𝒊𝒄𝒆. 𝑰𝒎𝒑𝒓𝒐𝒗𝒆. 𝑹𝒆𝒑𝒆𝒂𝒕.\n\n💫 Every question brings you one step closer to your goal.\n\n👇 𝑪𝒉𝒐𝒐𝒔𝒆 𝒂𝒏 𝒐𝒑𝒕𝒊𝒐𝒏 𝒃𝒆𝒍𝒐𝒘 𝒕𝒐 𝒄𝒐𝒏𝒕𝒊𝒏𝒖𝒆.\n\n━━━━━━━━━━━━━━━━━━━━\n\n❤️ 𓆩 𝑬𝑳𝑰𝑺𝑯𝑨 𓆪\n𝒀𝒐𝒖𝒓 𝑸𝒖𝒊𝒛 𝑪𝒐𝒎𝒑𝒂𝒏𝒊𝒐𝒏 ✨";
export const YPT_STUDY_LINK = "https://link.yeolpumta.com/P3R5cGU9Z3JvdXBJbnZpdGUmaWQ9NzQyMTQ5Nw==";

const MENU_ACCESS_KV_KEY = 'elisha:menu_access_users';

export async function getApprovedMenuUsers() {
  const arr = await kv.get(MENU_ACCESS_KV_KEY).catch(() => null);
  return Array.isArray(arr) ? arr.map(Number) : [8898755864];
}

export async function grantMenuAccess(userId) {
  const list = new Set(await getApprovedMenuUsers());
  list.add(Number(userId));
  await kv.set(MENU_ACCESS_KV_KEY, [...list]);
}

export async function hasMenuAccess(userId) {
  if (await isOwner(userId)) return true;
  const list = await getApprovedMenuUsers();
  return list.includes(Number(userId));
}

export async function buildExactStartView(user) {
  const displayName = user?.first_name || 'there';
  const fullName = [user?.first_name, user?.last_name].filter(Boolean).join(' ') || displayName;
  const me = await api.getMe();
  const botUname = me.username;
  const groupAddUrl = `https://t.me/${botUname}?startgroup=true`;

  const ov = await getSlotOverride(0, 'private_start_ui');
  const startUi = await kv.get('elisha:start_ui');
  const rawText = (ov && ov.customText) ? ov.customText : startUi?.text || DEFAULT_START_TEXT;
  const welcomeText = rawText
    .replaceAll('{{first_name}}', displayName)
    .replaceAll('{first_name}', displayName)
    .replaceAll('{{full_name}}', fullName)
    .replaceAll('{full_name}', fullName);

  let baseRows = [
    [{ text: '➕ Add to Group', url: groupAddUrl, style: 'success', _explicitStyle: true }],
    [{ text: '📘 Help & Commands', callback_data: 'start_help_commands', style: 'primary', _explicitStyle: true }],
    [{ text: '👑 Contact Owner', callback_data: 'contact_owner', style: 'primary', _explicitStyle: true }],
  ];

  if (Array.isArray(startUi?.buttons)) {
    const cut = value => Array.from(String(value)).slice(0, 64).join('');
    baseRows = startUi.buttons.filter(Array.isArray).map(row => row.flatMap(item => {
      if (!item || typeof item !== 'object' || !item.text || (!item.url && !item.callback_data)) return [];
      const button = { text: cut(item.text), ...(item.url ? { url: String(item.url) } : { callback_data: cut(item.callback_data) }) };
      if (['primary','success','danger'].includes(item.style)) button.style = item.style;
      if (item.icon_custom_emoji_id) button.icon_custom_emoji_id = String(item.icon_custom_emoji_id);
      return [button];
    })).filter(row => row.length);
  }

  let extraRows = [];
  if (ov && ov.buttonsJson) {
    try {
      const parsed = JSON.parse(ov.buttonsJson);
      const built = buildMarkupFromButtons(parsed, 'private_start_ui', 0);
      if (built && Array.isArray(built.inline_keyboard)) extraRows = built.inline_keyboard;
    } catch {
      // ignore
    }
  }

  return {
    text: welcomeText,
    reply_markup: { inline_keyboard: [...baseRows, ...extraRows] },
  };
}

export async function collectLiveMenuSnapshot() {
  const [grpRows, dmRow, adqRows, promoRows, qb, wk, envMap, nativeQuiz] = await Promise.all([
    db.select().from(groups).all().catch(() => []),
    db.get('SELECT COUNT(*) as c FROM dm_contacts').catch(() => ({ c: 0 })),
    db.select().from(allDayQuizConfigs).all().catch(() => []),
    db.select().from(promoCampaigns).all().catch(() => []),
    getQbSummary(),
    workerPing(),
    Promise.all([
      getEnv('GROQ_API_KEY'),
      getEnv('CLOUDFLARE_API_TOKEN'),
      getEnv('GEMINI_API_KEY'),
      getEnv('ELISHA_STUDY_PDF_API_KEY'),
    ]),
    readMenuQuizTelemetry(),
  ]);

  const approvedGroups = grpRows.filter((g) => g.isApproved !== false);
  const activeRuns = adqRows.filter((r) => r.active).length;
  const activePromos = promoRows.filter((p) => p.enabled).length;
  const aiKeyCount = envMap.filter((k) => Boolean(k)).length;
  const ist = getIstParts();

  return {
    ist,
    approvedGroupsCount: approvedGroups.length || grpRows.length,
    totalGroupsCount: grpRows.length,
    scholarsDmCount: Number(dmRow?.c || 0),
    qbTotal: qb.total,
    quizzesSaved: nativeQuiz.quizzesSaved,
    runsActive: nativeQuiz.runsActive,
    runsScheduled: nativeQuiz.runsScheduled,
    promoActive: activePromos,
    promoTotal: promoRows.length,
    aiKeys: aiKeyCount,
    telethonLive: Boolean(wk?.ok && wk?.telethon_connected),
    workerHttpOk: Boolean(wk?.ok),
  };
}

export async function buildProMenuView(owner) {
  const snap = await collectLiveMenuSnapshot();
  const hr = snap.ist.hour;
  const greet = hr < 12 ? 'Good Morning' : hr < 17 ? 'Good Afternoon' : 'Good Evening';
  const who = owner ? 'Musaddik 👑' : 'Scholar';
  const tfBadge = snap.telethonLive ? '🟢 Live' : '⚪ Standby';

  const text = [
    '╭━━━━━━━━━━━━━━━━━━━━━━╮',
    '   👑 <b>ELISHA ULTRA PRO HUB</b>   ',
    '╰━━━━━━━━━━━━━━━━━━━━━━╯',
    `✨ <i>${greet}, ${who}</i>  •  <code>${snap.ist.prettyIst}</code>`,
    '',
    '<blockquote>' +
      `🏘️ <b>Approved Groups:</b> <code>${snap.approvedGroupsCount}</code>  |  👥 <b>DM Scholars:</b> <code>${snap.scholarsDmCount.toLocaleString('en-IN')}</code>\n` +
      `📚 <b>Question Bank:</b> <code>${snap.qbTotal.toLocaleString('en-IN')}</code>  |  🚀 <b>Live / Sched:</b> <code>${snap.runsActive} / ${snap.runsScheduled}</code>\n` +
      `📣 <b>Promo Campaigns:</b> <code>${snap.promoActive} active / ${snap.promoTotal}</code>  |  ⚡ <b>AI Providers:</b> <code>${snap.aiKeys}</code>\n` +
      `☁️ <b>Core:</b> <code>Serverless 🟢</code>  |  🤖 <b>Userbot (5%):</b> ${tfBadge}` +
      '</blockquote>',
    '',
    '<i>Select a studio or control deck below:</i>',
  ].join('\n');

  const kb = [
    [
      { text: '⚡ AI Quiz Studio Pro', callback_data: 'mpro:qstudio' },
      { text: '📊 Poll Studio Pro', callback_data: 'mpro:pstudio' },
    ],
    [
      { text: '✦ Create Quiz', callback_data: 'menu_quiz_generation' },
      { text: '◈ Live Quiz', callback_data: 'menu_live_quiz' },
    ],
    [
      { text: '📋 Quiz & Polls Hub', callback_data: 'menu_quiz_polls' },
      { text: '🏆 Leaderboard & Stats', callback_data: 'menu_stats' },
    ],
    [
      { text: '◷ Schedule & Reminders', callback_data: 'menu_scheduling' },
      { text: '🔎 Live Info & Analytics', callback_data: 'mpro:intel' },
    ],
  ];

  if (owner) {
    kb.push(
      [
        { text: '📣 Promo Hub', callback_data: 'mpro:open_promo' },
        { text: '📩 Scholars DM Pro', callback_data: 'mpro:open_scholars' },
      ],
      [
        { text: '📢 Yakeen Announcer Pro', callback_data: 'ykpro:home' },
        { text: '🕵️ DM Report PDF', callback_data: 'dmrep:p:0' },
      ],
      [
        { text: '🎛️ Owner Cockpit', callback_data: 'mpro:open_owner_dash' },
        { text: '🛡️ Guards & Silence', callback_data: 'mpro:guards' },
      ],
      [
        { text: '➤ Send Message', callback_data: 'manual_message_start' },
        { text: '⌫ Delete Messages', callback_data: 'delete_bot_message' },
      ],
      [
        { text: '◉ Group Auto-Delete', callback_data: 'menu_group_mute' },
        { text: '🔄 Refresh Live Info', callback_data: 'mpro:home' },
      ]
    );
  } else {
    kb.push([{ text: '🔄 Refresh Live Info', callback_data: 'mpro:home' }]);
  }

  kb.push([
    { text: '❓ Pro Command Guide', callback_data: 'mpro:guide' },
    { text: '◆ Premium', callback_data: 'menu_premium' },
  ]);

  return { text, reply_markup: { inline_keyboard: kb } };
}

export async function renderGuardsSummaryView() {
  const [grps, tsRows, blRows, spRows] = await Promise.all([
    db.select().from(groups).all().catch(() => []),
    db.select().from(totalSilenceSettings).where(eq(totalSilenceSettings.enabled, true)).all().catch(() => []),
    db.select().from(bioLinkSettings).where(eq(bioLinkSettings.enabled, true)).all().catch(() => []),
    db.select().from(memberStickerSettings).where(eq(memberStickerSettings.enabled, true)).all().catch(() => []),
  ]);
  const text =
    '🛡️ <b>ELISHA GUARDS &amp; SILENCE DECK</b>\n' +
    '━━━━━━━━━━━━━━━━━━\n' +
    `• 🏘️ <b>Tracked Groups:</b> <code>${grps.length}</code>\n` +
    `• 🤐 <b>Total Silence Active:</b> <code>${tsRows.length}</code> group(s)\n` +
    `• 🔗 <b>Bio-Link Pro Active:</b> <code>${blRows.length}</code> group(s)\n` +
    `• 🎟 <b>Sticker Pass Active:</b> <code>${spRows.length}</code> group(s)\n` +
    '• 🪪 <b>Join-Request 20-Quiz AutoDM:</b> <code>🟢 ACTIVE</code>\n\n' +
    '<i>Select any group in Settings to toggle protections live:</i>';
  return {
    text,
    reply_markup: {
      inline_keyboard: [
        [{ text: '⚙️ Open Group Settings', callback_data: 'menu_settings' }],
        [{ text: '🔘 Easy Buttons & UI Studio', callback_data: 'ebtn:hub:0' }],
        [{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }],
      ],
    },
  };
}

export async function renderOwnerCockpitView() {
  const snap = await collectLiveMenuSnapshot();
  const miniUrl = await getEnv('MINIAPP_URL', '');
  const wkUrl = await getEnv('WORKER_URL', '');
  const text =
    '🎛️ <b>ELISHA OWNER COCKPIT (HYBRID PRO)</b>\n' +
    '━━━━━━━━━━━━━━━━━━\n' +
    `• ☁️ <b>Serverless Runtime:</b> <code>Online 🟢</code>\n` +
    `• 🚂 <b>Railway 5% Worker:</b> <code>${snap.telethonLive ? '🟢 Telethon Connected' : wkUrl ? '🟡 HTTP Only' : '🔴 Not Linked'}</code>\n` +
    `• 📚 <b>Question Bank:</b> <code>${snap.qbTotal.toLocaleString('en-IN')}</code>\n` +
    `• 👥 <b>DM Scholars:</b> <code>${snap.scholarsDmCount.toLocaleString('en-IN')}</code>\n` +
    `• 🏘️ <b>Groups:</b> <code>${snap.totalGroupsCount}</code>\n` +
    `• 🎓 <b>Mini App URL:</b> <code>${escapeHtml(miniUrl || 'Not set')}</code>\n\n` +
    '<i>Quick Owner Commands:</i> <code>/settings</code> · <code>/promo</code> · <code>/buttons</code> · <code>/setworker</code> · <code>/broadcast</code>';
  const kb = [];
  if (miniUrl) kb.push([{ text: '🎓 Launch ELISHA Academy Pro', web_app: { url: miniUrl } }]);
  kb.push(
    [
      { text: '⚙️ Group Settings', callback_data: 'menu_settings' },
      { text: '🔘 Easy Buttons', callback_data: 'ebtn:hub:0' },
    ],
    [
      { text: '📚 Question Bank', callback_data: 'el:qb' },
      { text: '🚂 Ping Railway Worker', callback_data: 'el:worker' },
    ],
    [{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }]
  );
  return { text, reply_markup: { inline_keyboard: kb } };
}

export async function sendContactOwnerReply(cq) {
  await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
  let ownerName = 'Musaddik';
  try {
    const ch = await api.getChat({ chat_id: PRIMARY_OWNER_ID });
    const nm = [ch?.first_name, ch?.last_name].filter(Boolean).join(' ').trim();
    if (nm) ownerName = nm;
  } catch {
    // fallback
  }
  const prefix = 'Contact owner: ';
  await api.sendMessage({
    chat_id: cq.message.chat.id,
    text: `${prefix}<a href="tg://user?id=${PRIMARY_OWNER_ID}">${escapeHtml(ownerName)}</a>`,
    parse_mode: 'HTML',
    disable_web_page_preview: true,
  }).catch(() => {});
}


// ── COMPLETE EXACT `/menu` SUB-MENUS (100% Parity with menu_callbacks.py!) ──
export async function renderMenuQuizGenerationView() {
  const s = await getQbSummary();
  return {
    text:
      '✦ <b>CREATE &amp; MANAGE QUIZZES</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `📚 <b>Question Bank:</b> <code>${s.total.toLocaleString('en-IN')}</code> verified NEET/JEE questions\n\n` +
      '<i>Choose how you want to launch a quiz:</i>',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '📚 Library Quiz Builder', callback_data: 'libq:home' },
          { text: '✨ Create New Quiz', callback_data: 'mpro:pstudio' },
        ],
        [
          { text: '💧 Drip Practice', callback_data: 'mqz:drip' },
          { text: '🌞 All-Day Quiz', callback_data: 'adpro:list' },
        ],
        [{ text: '⬅️ Back', callback_data: 'mpro:home' }],
      ],
    },
  };
}

export async function renderMenuLibrarySubjectsView() {
  const s = await getQbSummary();
  const rows = [];
  const subs = s.bySubject.slice(0, 10);
  for (let i = 0; i < subs.length; i += 2) {
    rows.push(
      subs.slice(i, i + 2).map((r) => ({
        text: `📖 ${String(r.subject || 'Quiz').slice(0, 14)} (${r.cnt})`,
        callback_data: `qrun:${String(r.subject || 'ALL').slice(0, 24)}`,
      }))
    );
  }
  rows.push([{ text: '🎲 Random NEET Quiz', callback_data: 'qrun:ALL' }]);
  rows.push([{ text: '⬅️ Back', callback_data: 'menu_quiz_generation' }]);
  return {
    text: `📚 <b>ELISHA QUESTION LIBRARY (${s.total.toLocaleString('en-IN')} MCQs)</b>\n━━━━━━━━━━━━━━━━━━\nTap any subject to fire a live quiz poll right here:`,
    reply_markup: { inline_keyboard: rows },
  };
}

export async function renderMenuLiveQuizView() {
  const grpRows = await db.select().from(groups).all().catch(() => []);
  const adqRows = await db.select().from(allDayQuizConfigs).all().catch(() => []);
  const activeCnt = adqRows.filter((c) => c.active).length;
  return {
    text:
      '◈ <b>LIVE QUIZ CONTROL DECK</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• 🏘️ <b>Groups:</b> <code>${grpRows.length}</code>  |  🚀 <b>Active All-Day Quizzes:</b> <code>${activeCnt}</code>\n\n` +
      '<i>Control live quizzes, silence or post messages across your groups:</i>',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '▶️ Start Quiz', callback_data: 'mpro:pstudio' },
          { text: '⏹️ Pause/Stop Runs', callback_data: 'adpro:list' },
        ],
        [
          { text: '🔇 Mute / Silence Group', callback_data: 'menu_group_mute' },
          { text: '🔊 Group Settings', callback_data: 'menu_settings' },
        ],
        [{ text: '📢 Send Message to Group', callback_data: 'manual_message_start' }],
        [{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }],
      ],
    },
  };
}

export async function renderMenuQuizPollsHubView() {
  const s = await getQbSummary();
  return {
    text:
      '📋 <b>QUIZ &amp; POLLS MASTER HUB</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `📚 <b>Bank:</b> <code>${s.total.toLocaleString('en-IN')}</code> MCQs ready\n` +
      'Choose any studio below:',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '📝 Create New Quiz', callback_data: 'menu_quiz_generation' },
          { text: '▶️ Live Quiz', callback_data: 'menu_live_quiz' },
        ],
        [
          { text: '⏰ Schedule Quiz', callback_data: 'adpro:list' },
          { text: '📈 Quiz Statistics', callback_data: 'menu_stats' },
        ],
        [
          { text: '⚡ AI Quiz Studio Pro', callback_data: 'mpro:qstudio' },
          { text: '📊 Poll Studio Pro', callback_data: 'mpro:pstudio' },
        ],
        [{ text: '🖼️ Option Photo Settings', callback_data: 'poll_option_photos_menu' }],
        [{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }],
      ],
    },
  };
}

export async function renderMenuStatsHubView() {
  return {
    text:
      '🏆 <b>LEADERBOARD &amp; STATS HUB</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      'View live rankings, points, your quiz accuracy or Yakeen test syllabus:',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '🏆 Today Study Board', callback_data: 'st:board' },
          { text: '👑 All-Time Richest', callback_data: 'mstat:richest' },
        ],
        [
          { text: '🪪 My Profile', callback_data: 'mstat:me' },
          { text: '📜 Syllabus Progress', callback_data: 'ykpro:home' },
        ],
        [{ text: '⬅️ Back', callback_data: 'mpro:home' }],
      ],
    },
  };
}

export async function renderMenuLiveIntelView() {
  const snap = await collectLiveMenuSnapshot();
  return {
    text:
      '🔎 <b>LIVE INFO &amp; REAL-TIME ANALYTICS</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• 🕒 <b>IST Time:</b> <code>${snap.ist.prettyIst}</code>\n` +
      `• 🏘️ <b>Groups Managed:</b> <code>${snap.totalGroupsCount}</code> (${snap.approvedGroupsCount} approved)\n` +
      `• 👥 <b>DM Scholars Pool:</b> <code>${snap.scholarsDmCount.toLocaleString('en-IN')}</code>\n` +
      `• 📚 <b>Question Bank:</b> <code>${snap.qbTotal.toLocaleString('en-IN')}</code> verified MCQs\n` +
      `• 🚀 <b>All-Day Quiz Runs:</b> <code>${snap.runsActive} active / ${snap.runsScheduled} paused</code>\n` +
      `• 📣 <b>Promo Campaigns:</b> <code>${snap.promoActive} active / ${snap.promoTotal} total</code>\n` +
      `• ⚡ <b>AI Keys Configured:</b> <code>${snap.aiKeys}</code>\n` +
      `• 🚂 <b>Railway 5% Telethon:</b> ${snap.telethonLive ? '🟢 Live' : '⚪ Standby'}`,
    reply_markup: {
      inline_keyboard: [
        [
          { text: '🔄 Refresh Intel', callback_data: 'mpro:intel' },
          { text: '🎛️ Owner Cockpit', callback_data: 'mpro:open_owner_dash' },
        ],
        [{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }],
      ],
    },
  };
}

export async function renderGroupAutoDeleteMuteHub() {
  const [grpRows, tsRows] = await Promise.all([
    db.select().from(groups).all().catch(() => []),
    db.select().from(totalSilenceSettings).all().catch(() => []),
  ]);
  const tsMap = new Map(tsRows.map((r) => [Number(r.chatId), Boolean(r.enabled)]));
  const kb = grpRows.slice(0, 12).map((g) => {
    const on = Boolean(tsMap.get(Number(g.id)));
    const safeTitle = Array.from(String(g.title || g.id)).filter((c) => c.length === 2 || !/[\uD800-\uDFFF]/.test(c)).slice(0, 22).join('');
    return [
      { text: `${on ? '🤐 SILENCED' : '🔊 Open'} — ${safeTitle}`, callback_data: `el:tog:silence:${g.id}:mutehub` },
      { text: '⚙️', callback_data: `settings_group:${g.id}` },
    ];
  });
  kb.push([{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }]);
  return {
    text: '◉ <b>GROUP AUTO-DELETE &amp; TOTAL SILENCE HUB</b>\n━━━━━━━━━━━━━━━━━━\nTap any group to toggle Total Silence ON/OFF instantly, or tap ⚙️ for full group settings:',
    reply_markup: { inline_keyboard: kb },
  };
}

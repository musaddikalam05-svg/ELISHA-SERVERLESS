import { getAccessibleSettingsGroups } from './settings_rbac.js';
import { canApplySettingsInput } from './settings_rbac.js';
import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq, and } from 'sdk/db';
import { countAllowedLinks } from './phase4/link_type_rules.js';
import {
  groups,
  totalSilenceSettings,
  bioLinkSettings,
  memberStickerSettings,
  quietModeSettings,
  allDayQuizConfigs,
  promoCampaigns,
  bannedWords,
  bannedStickers,
  approvedMembers,
  wordTriggers,
  chupLocks,
} from '../schema.js';
import {
  canManageGroupSettings,
  escapeHtml,
  formatMinuteClock,
  getEnv,
  getGroupSettingsMap,
  isOwner,
  nowSec,
  parseBoolSetting,
  safeKvDel,
  safeRun,
  safeSlice,
  setGroupSetting,
} from './config.js';

export const ADV_DEFAULTS = {
  media_photo: true,
  media_video: true,
  media_voice: true,
  media_audio: true,
  media_document: true,
  media_sticker: true,
  media_gif: true,
  media_round_video: true,
  media_contact: true,
  media_location: true,
  media_poll: true,
  alpha_arabic: true,
  alpha_cyrillic: true,
  alpha_cjk: true,
  alpha_korean: true,
  alpha_latin: true,
  alpha_devanagari: true,
  adult_filter: false,
  adult_names: false,
  adult_media: false,
  adult_media_action: 'ban',
  adult_media_mute_mins: 360,
  max_length: 0,
  min_length: 0,
  max_mentions: 0,
  max_hashtags: 0,
  forwards_allowed: true,
  delete_joined: false,
  delete_left: false,
  delete_pinned: false,
  delete_chat_photo: false,
  delete_commands: false,
  block_channel_posts: false,
  remove_channel_autoposts: false,
  need_username: false,
  need_photo: false,
  no_name_links: false,
  must_join_channel: '',
  lock_general_topic: false,
  banned_words_enabled: false,
  admin_call: false,
  admin_call_cooldown: 60,
  log_channel: '',
  block_adding_bots: true,
  block_links: false,
  block_qr: false,
  emergency_mute: false,
  leave_messages: false,
  leave_text: '👋 {name} left {group}.',
  join_verify_disabled: false,
  flood_limit: 0,
  warn_limit: 5,
  permission_messages: true,
  permission_photos: true,
  permission_videos: true,
  permission_audio: true,
  permission_voice: true,
  permission_files: true,
  permission_polls: false,
  permission_stickers: true,
  permission_links: false,
  permission_invite: true,
  permission_pin: false,
  permission_change_info: false,
};

export const LINK_TYPE_ITEMS = [
  ['link_allow_youtube', '▶️ YouTube', true],
  ['link_allow_tg_group', '💬 TG Group/Ch', false],
  ['link_allow_tg_bot', '🤖 TG Bot', false],
  ['link_allow_instagram', '📸 Instagram', false],
  ['link_allow_whatsapp', '🟢 WhatsApp', false],
  ['link_allow_facebook', '📘 Facebook', false],
  ['link_allow_twitter', '✖️ X / Twitter', false],
  ['link_allow_discord', '🎮 Discord', false],
  ['link_allow_tiktok', '🎵 TikTok/Snap', false],
  ['link_allow_other', '🌐 Other URLs', false],
];

export const PERM_ITEMS = [
  ['permission_messages', '💬 Text Messages'],
  ['permission_photos', '🖼 Photos'],
  ['permission_videos', '▶️ Videos'],
  ['permission_voice', '🎙 Voice Notes'],
  ['permission_audio', '🎵 Audio'],
  ['permission_files', '📎 Documents/Files'],
  ['permission_stickers', '🎭 Stickers & GIFs'],
  ['permission_polls', '📊 Polls'],
  ['permission_links', '🔗 Link Previews'],
  ['permission_invite', '➕ Add Members'],
  ['permission_pin', '📌 Pin Messages'],
  ['permission_change_info', '✏️ Change Info'],
];

const ADV_WIZ_KEY = (uid) => `elisha:adv_wiz:${uid}`;
const CUSTOM_CMDS_KEY = (chatId) => `elisha:grp_custom_cmds:${chatId}`;

export async function clearAdvSettingsWizard(uid) {
  await safeKvDel(ADV_WIZ_KEY(uid));
}

export async function setAdvSettingsWizard(uid, obj) {
  await kv.set(ADV_WIZ_KEY(uid), { ...obj, ts: nowSec() }, { ttl: 600 }).catch(() => {});
}

export function hydrateAdvSettings(rawMap) {
  const out = { ...ADV_DEFAULTS };
  for (const [k, defVal] of Object.entries(ADV_DEFAULTS)) {
    if (rawMap[k] === undefined) continue;
    if (typeof defVal === 'boolean') out[k] = parseBoolSetting(rawMap[k], defVal);
    else if (typeof defVal === 'number') {
      const n = Number(rawMap[k]);
      out[k] = Number.isFinite(n) ? n : defVal;
    } else out[k] = String(rawMap[k]);
  }
  for (const [k, , defAllow] of LINK_TYPE_ITEMS) {
    out[k] = parseBoolSetting(rawMap[k], defAllow);
  }
  return out;
}

const ONOFF = (v) => (v ? '🟢 ON' : '⚪ OFF');
const ALLOW_BAN = (allowed) => (allowed ? '✅ Allowed' : '🚫 Blocked');

export async function renderDmSettingsGroupPicker(userId = 0) {
  const grpRows = await db.select().from(groups).all().catch(() => []);
  const owner=userId?await isOwner(userId):true;
  const visible=await getAccessibleSettingsGroups(userId,grpRows);
  if(!owner&&!visible.length)return null;
  const kb=visible.map(g=>[{text:`📍 ${g.title || g.name || 'Unnamed Group'}`,callback_data:`settings_group:${g.id}`}]);
  if (!kb.length) kb.push([{ text: '📍 No approved groups found', callback_data: 'menu_settings' }]);
  return {
    text: '⚙️ Settings\n<i>Which group would you like to manage?</i>',
    reply_markup: { inline_keyboard: kb },
  };
}

// 100% EXACT `/settings` Group Card + Buttons!
export async function renderExactGroupSettingsPanel(chatId, showSwitchBtn = true) {
  const [g, qm, advRaw, tsRow] = await Promise.all([
    db.select().from(groups).where(eq(groups.id, chatId)).get().catch(() => null),
    db.select().from(quietModeSettings).where(eq(quietModeSettings.chatId, chatId)).get().catch(() => null),
    getGroupSettingsMap(chatId),
    db.select().from(totalSilenceSettings).where(eq(totalSilenceSettings.chatId, chatId)).get().catch(() => null),
  ]);

  const adv = hydrateAdvSettings(advRaw);
  const groupName = g?.title || `Group ${chatId}`;
  const wordsOn = Boolean(adv.banned_words_enabled);
  const floodOn = Number(adv.flood_limit || 0) >= 3;
  const linksOn = Boolean(adv.block_links);
  const qrOn = Boolean(adv.block_qr);
  const muteOn = Boolean(g?.muteEnabled);
  const emergencyOn = Boolean(adv.emergency_mute);
  const welcomeOn = Boolean(g?.welcomeEnabled);

  const nightOn = Boolean(qm?.nightEnabled);
  const nightStart = qm?.nightStartMinute ?? 1380;
  const nightEnd = qm?.nightEndMinute ?? 360;
  const dayOn = Boolean(qm?.dayEnabled);
  const dayStart = qm?.dayStartMinute ?? 540;
  const dayEnd = qm?.dayEndMinute ?? 1020;

  const dot = (v) => (v ? '🟢' : '⚪');
  const activeCount = [floodOn, linksOn, wordsOn, qrOn, muteOn, nightOn, dayOn, welcomeOn].filter(Boolean).length;
  const examTarget = escapeHtml(g?.examTarget || 'NEET');
  const floodLim = Number(adv.flood_limit || 5);

  const text =
    `⚙️ ✨ ${escapeHtml(groupName)} ✨\n` +
    `<code>${chatId}</code>\n\n` +
    '━━━━━━━━━━━━━━━━━━\n' +
    `🛡️ <b>${activeCount}/8 protections active</b>\n\n` +
    `🧬 Exam target — <b>${examTarget}</b>\n` +
    '━━━━━━━━━━━━━━━━━━\n\n' +
    '—\n\n' +
    '🛡️ <b>Protection</b>\n' +
    `${dot(floodOn)} Anti-flood  <i>(limit 5)</i>\n` +
    `${dot(linksOn)} Link filter\n` +
    `${dot(wordsOn)} Foul-language filter\n` +
    `${dot(qrOn)} QR code blocker\n` +
    `${dot(muteOn)} General mute\n\n` +
    '🕘 <b>Quiet Hours</b>\n' +
    `${dot(nightOn)} Night mode  <i>(${formatMinuteClock(nightStart)} – ${formatMinuteClock(nightEnd)})</i>\n` +
    `${dot(dayOn)} Class Mode  <i>(${formatMinuteClock(dayStart)} – ${formatMinuteClock(dayEnd)})</i>\n\n` +
    '💬 <b>Community</b>\n' +
    `${dot(welcomeOn)} Welcome greetings\n` +
    `⚠️ Warn limit — <b>${g?.warnLimit || 5}</b>\n\n` +
    '<i>Pick a section below to configure ↓</i>';

  const kb = [
    [
      { text: '📈 Study Tracker', callback_data: `settings_section:${chatId}:study` },
      { text: '📊 Quiz & Polls', callback_data: `settings_quiz_polls:${chatId}` },
    ],
    [
      { text: '🏆 Engagement', callback_data: `settings_engagement:${chatId}` },
      { text: 'Syllabus Lookups', callback_data: `settings_section:${chatId}:syllabus` },
    ],
    [
      { text: '💬 Chatty AI', callback_data: `settings_chatty_ai:${chatId}` },
      { text: '👋 Welcome Messages', callback_data: `settings_welcome:${chatId}` },
    ],
    [
      { text: '📕 Leave Messages', callback_data: `settings_leave:${chatId}` },
      { text: '🔨 Moderation', callback_data: `settings_moderation:${chatId}` },
    ],
    [
      { text: '🛡️ Anti-Spam', callback_data: `settings_antispam:${chatId}` },
      { text: '⚙️ Settings & Utility', callback_data: `settings_utility:${chatId}` },
    ],
    [{ text: '📢 Tagging & Broadcast', callback_data: `settings_broadcast:${chatId}` }],
    [{ text: '🧬 Exam Target: NEET', callback_data: `settings_section:${chatId}:neet` }],
    [{ text: '✨ Premium', callback_data: `settings_section:${chatId}:premium` }],
    [{ text: '⚡ Easy Buttons Studio (64+ Slots)', callback_data: `ebtn:hub:${chatId}` }],
    [{ text: '🎮 More Settings', callback_data: `adv:${chatId}:page:home` }],
  ];
  kb.push([{ text: '🔄 Switch group', callback_data: 'menu_settings' }]);
  return { text, reply_markup: { inline_keyboard: kb } };
}

// ── FULL `/settings` SUB-PANELS (Including Quiet Hours Night/Class Time Picker!) ──
export async function renderSettingsSubPanel(section, chatId) {
  const [g, qm, advRaw, ts, bl, sp, adq] = await Promise.all([
    db.select().from(groups).where(eq(groups.id, chatId)).get().catch(() => null),
    db.select().from(quietModeSettings).where(eq(quietModeSettings.chatId, chatId)).get().catch(() => null),
    getGroupSettingsMap(chatId),
    db.select().from(totalSilenceSettings).where(eq(totalSilenceSettings.chatId, chatId)).get().catch(() => null),
    db.select().from(bioLinkSettings).where(eq(bioLinkSettings.chatId, chatId)).get().catch(() => null),
    db.select().from(memberStickerSettings).where(eq(memberStickerSettings.chatId, chatId)).get().catch(() => null),
    db.select().from(allDayQuizConfigs).where(eq(allDayQuizConfigs.chatId, chatId)).get().catch(() => null),
  ]);
  const adv = hydrateAdvSettings(advRaw);
  const title = escapeHtml(g?.title || `Group ${chatId}`);
  const backRow = [{ text: '⬅️ Back to Settings', callback_data: `settings_group:${chatId}` }];

  if (section === 'quiet') {
    const nOn = Boolean(qm?.nightEnabled);
    const nS = qm?.nightStartMinute ?? 1380;
    const nE = qm?.nightEndMinute ?? 360;
    const dOn = Boolean(qm?.dayEnabled);
    const dS = qm?.dayStartMinute ?? 540;
    const dE = qm?.dayEndMinute ?? 1020;
    return {
      text:
        `🕘 <b>QUIET HOURS (NIGHT &amp; CLASS MODE) — ${title}</b>\n` +
        '━━━━━━━━━━━━━━━━━━\n' +
        `🌙 <b>Night Mode:</b> ${ONOFF(nOn)}  (<code>${formatMinuteClock(nS)} – ${formatMinuteClock(nE)} IST</code>)\n` +
        `☀️ <b>Class Mode:</b> ${ONOFF(dOn)}  (<code>${formatMinuteClock(dS)} – ${formatMinuteClock(dE)} IST</code>)\n\n` +
        '<i>Auto-enforced every minute by Serverless scheduler_tick!</i>',
      reply_markup: {
        inline_keyboard: [
          [
            { text: `🌙 Night Mode: ${ONOFF(nOn)}`, callback_data: `qm:tog:${chatId}:night` },
            { text: `☀️ Class Mode: ${ONOFF(dOn)}`, callback_data: `qm:tog:${chatId}:day` },
          ],
          [
            { text: `🌙 Start: ${formatMinuteClock(nS)}`, callback_data: `qm:cyc:${chatId}:ns` },
            { text: `🌙 End: ${formatMinuteClock(nE)}`, callback_data: `qm:cyc:${chatId}:ne` },
          ],
          [
            { text: `☀️ Start: ${formatMinuteClock(dS)}`, callback_data: `qm:cyc:${chatId}:ds` },
            { text: `☀️ End: ${formatMinuteClock(dE)}`, callback_data: `qm:cyc:${chatId}:de` },
          ],
          [
            { text: '✏️ Custom Night Time', callback_data: `qm:custom:${chatId}:night` },
            { text: '✏️ Custom Class Time', callback_data: `qm:custom:${chatId}:day` },
          ],
          [
            { text: '🔔 Night ON Msg', callback_data: `qnotif:${chatId}:night:open` },
            { text: '🔔 Class ON Msg', callback_data: `qnotif:${chatId}:day:open` },
          ],
          backRow,
        ],
      },
    };
  }

  if (section === 'antispam') {
    return {
      text: `🛡️ <b>ANTI-SPAM — ${title}</b>\n━━━━━━━━━━━━━━━━━━\nToggle group anti-spam shields &amp; per-platform link rules:`,
      reply_markup: {
        inline_keyboard: [
          [
            { text: `🚫 Banned Words: ${ONOFF(adv.banned_words_enabled)}`, callback_data: `adv:${chatId}:tog:banned_words_enabled:sub_antispam` },
            { text: `🔗 Link Filter: ${ONOFF(adv.block_links)}`, callback_data: `adv:${chatId}:tog:block_links:sub_antispam` },
          ],
          [
            { text: `🌊 Flood Guard (${adv.flood_limit || 'OFF'})`, callback_data: `adv:${chatId}:cycle:flood:sub_antispam` },
            { text: `⬛ QR Blocker: ${ONOFF(adv.block_qr)}`, callback_data: `adv:${chatId}:tog:block_qr:sub_antispam` },
          ],
          [
            { text: `🛡️ Anti-Bot: ${ONOFF(adv.block_adding_bots)}`, callback_data: `adv:${chatId}:tog:block_adding_bots:sub_antispam` },
            { text: `🧬 Bio-Link: ${ONOFF(Boolean(bl?.enabled))}`, callback_data: `el:tog:biolink:${chatId}:sub_antispam` },
          ],
          [
            { text: `🎛 BIO LINK TYPES (Allow/Ban) · ${bioLtr.allowed} Allowed`, callback_data: `ltr:open:bio:${chatId}` },
            { text: '⏱️ Topic Auto-Delete', callback_data: `topic_autodelete:${chatId}:open:0` },
          ],
          backRow,
        ],
      },
    };
  }

  if (section === 'moderation') {
    const tsOn = Boolean(ts?.enabled);
    const spOn = Boolean(sp?.enabled);
    return {
      text: `🔨 <b>MODERATION — ${title}</b>\n━━━━━━━━━━━━━━━━━━\nManage locks, silence, quiet hours, sticker pass &amp; Railway purge:`,
      reply_markup: {
        inline_keyboard: [
          [
            { text: `🤐 Total Silence: ${ONOFF(tsOn)}`, callback_data: `el:tog:silence:${chatId}:sub_moderation` },
            { text: `🎟 Sticker Pass: ${ONOFF(spOn)}`, callback_data: `el:tog:sticker:${chatId}:sub_moderation` },
          ],
          [
            { text: `📢 Emergency Mute: ${ONOFF(adv.emergency_mute)}`, callback_data: `adv:${chatId}:tog:emergency_mute:sub_moderation` },
            { text: `🪪 Join Verify: ${ONOFF(!adv.join_verify_disabled)}`, callback_data: `adv:${chatId}:tog:join_verify_disabled:sub_moderation` },
          ],
          [
            { text: '🕘 Quiet Hours (Night/Class)', callback_data: `settings_quiet:${chatId}` },
            { text: `⚠️ Warn Limit: ${adv.warn_limit}`, callback_data: `adv:${chatId}:cycle:warn_limit:sub_moderation` },
          ],
          [
            { text: '🧹 Purge 1d (Railway)', callback_data: `el:purge:1d:${chatId}` },
            { text: '👻 Scan Ghosts', callback_data: `el:ghosts:${chatId}` },
          ],
          backRow,
        ],
      },
    };
  }

  if (section === 'quiz_polls') {
    const adqOn = Boolean(adq?.active);
    return {
      text: `📊 <b>QUIZ &amp; POLLS — ${title}</b>\n━━━━━━━━━━━━━━━━━━\n• <b>All-Day Quiz:</b> ${ONOFF(adqOn)} (${adq?.intervalMinutes || 15}m interval)\n• <b>Drip Mode:</b> <code>${escapeHtml(g?.dripMode || 'off')}</code>\n• <b>Quiz Topic ID:</b> <code>${g?.quizThreadId || 'General'}</code>`,
      reply_markup: {
        inline_keyboard: [
          [
            { text: `🧠 All-Day Quiz: ${ONOFF(adqOn)}`, callback_data: `el:tog:adq:${chatId}:sub_quiz_polls` },
            { text: '📥 Post Poll Now', callback_data: `pstu:fire:${chatId}:ALL` },
          ],
          [{ text: '🎛 All-Day Pro Studio', callback_data: `adpro:grp:${chatId}` }],
          backRow,
        ],
      },
    };
  }

  if (section === 'chatty_ai') {
    const aiOn = g ? Boolean(g.aiEnabled) : true;
    const pers = String(advRaw.ai_personality || 'neutral').toUpperCase();
    return {
      text: `💬 <b>CHATTY AI — ${title}</b>\n━━━━━━━━━━━━━━━━━━\n• <b>Group AI Replies:</b> ${ONOFF(aiOn)}\n• <b>Personality:</b> <code>${escapeHtml(pers)}</code>\nTap below to toggle or switch between all 5 ELISHA AI personalities:`,
      reply_markup: {
        inline_keyboard: [
          [{ text: `🤖 Group AI: ${ONOFF(aiOn)}`, callback_data: `el:tog:ai:${chatId}:sub_chatty_ai` }],
          [{ text: '🎭 Switch Personality (5 Modes)', callback_data: `gai:grp:${chatId}` }],
          backRow,
        ],
      },
    };
  }

  if (section === 'welcome') {
    const wOn = Boolean(g?.welcomeEnabled);
    return {
      text: `👋 <b>WELCOME MESSAGES — ${title}</b>\n━━━━━━━━━━━━━━━━━━\n• <b>Status:</b> ${ONOFF(wOn)}\n• <b>Delete Service Join Msg:</b> ${ONOFF(adv.delete_joined)}`,
      reply_markup: {
        inline_keyboard: [
          [{ text: `👋 Welcome: ${ONOFF(wOn)}`, callback_data: `el:tog:welcome:${chatId}:sub_welcome` }],
          [{ text: '✏️ Edit Welcome Text & Buttons', callback_data: `ebtn:open:welcome_card:${chatId}` }],
          [{ text: `🗑 Auto-Delete Join Service: ${ONOFF(adv.delete_joined)}`, callback_data: `adv:${chatId}:tog:delete_joined:sub_welcome` }],
          backRow,
        ],
      },
    };
  }

  if (section === 'leave') {
    return {
      text: `📕 <b>LEAVE MESSAGES — ${title}</b>\n━━━━━━━━━━━━━━━━━━\n• <b>Leave Message:</b> ${ONOFF(adv.leave_messages)}\n• <b>Text:</b> <i>${escapeHtml(safeSlice(adv.leave_text, 120))}</i>\n• <b>Delete Service Left Msg:</b> ${ONOFF(adv.delete_left)}`,
      reply_markup: {
        inline_keyboard: [
          [{ text: `📕 Leave Messages: ${ONOFF(adv.leave_messages)}`, callback_data: `adv:${chatId}:tog:leave_messages:sub_leave` }],
          [{ text: '✏️ Edit Leave Message Text', callback_data: `adv:${chatId}:input:leave_text` }],
          [{ text: `🗑 Auto-Delete Left Msg: ${ONOFF(adv.delete_left)}`, callback_data: `adv:${chatId}:tog:delete_left:sub_leave` }],
          backRow,
        ],
      },
    };
  }

  if (section === 'utility') {
    return {
      text: `⚙️ <b>SETTINGS &amp; UTILITY — ${title}</b>\n━━━━━━━━━━━━━━━━━━\n• <b>Profile Cards:</b> ${ONOFF(g ? Boolean(g.profileEnabled) : true)}\n• <b>More Settings:</b> Full 20-panel granular guard &amp; permissions editor`,
      reply_markup: {
        inline_keyboard: [
          [{ text: '🎮 Open More Settings (20 Panels)', callback_data: `adv:${chatId}:page:home` }],
          [{ text: '🔘 Easy Buttons & UI Studio', callback_data: `ebtn:hub:${chatId}` }],
          backRow,
        ],
      },
    };
  }

  if (section === 'study') {
    return {
      text: `📈 <b>STUDY TRACKER — ${title}</b>\n━━━━━━━━━━━━━━━━━━\nMembers can log daily Physics/Chemistry/Biology/Maths study hours via <code>/tracker</code> &amp; view daily rankers via <code>/statsmembers</code>.`,
      reply_markup: { inline_keyboard: [[{ text: '📈 Open My Tracker', callback_data: 'st:home' }, { text: '🏆 Study Board', callback_data: 'st:board' }], backRow] },
    };
  }
  if (section === 'syllabus') {
    return {
      text: `📋 <b>SYLLABUS LOOKUPS — ${title}</b>\n━━━━━━━━━━━━━━━━━━\nFull 30-Test Yakeen NEET 2.0 2027 schedule &amp; chapter syllabus live via <code>/yakeen</code> &amp; <code>/rts</code>.`,
      reply_markup: { inline_keyboard: [[{ text: '📢 Open Yakeen 2.0 Planner', callback_data: 'ykpro:home' }], backRow] },
    };
  }
  if (section === 'engagement') {
    const srOn = parseBoolSetting(advRaw.smart_reactions_enabled, false);
    return {
      text: `🏆 <b>ENGAGEMENT — ${title}</b>\n━━━━━━━━━━━━━━━━━━\n• <b>Smart Reactions:</b> ${ONOFF(srOn)}\n• <b>First-3 Drop:</b> <code>/first3 25</code>\n• <b>Leaderboards:</b> <code>/leaderboard</code> · <code>/richest</code>`,
      reply_markup: { inline_keyboard: [[{ text: `✨ Smart Reactions: ${ONOFF(srOn)}`, callback_data: `sr:tog:${chatId}:0` }], backRow] },
    };
  }
  if (section === 'broadcast') {
    return {
      text: `📢 <b>TAGGING &amp; BROADCAST — ${title}</b>\n━━━━━━━━━━━━━━━━━━\n• <b>Promo Hub:</b> <code>/promo</code>\n• <b>7-Day Video Story:</b> <code>/videostory</code>\n• <b>Send Message:</b> Post text/media cleanly into this group`,
      reply_markup: {
        inline_keyboard: [
          [{ text: '📣 Open Promo Hub', callback_data: 'mpro:open_promo' }, { text: '➤ Send to Group', callback_data: `mmsg:pick:${chatId}` }],
          backRow,
        ],
      },
    };
  }
  if (section === 'neet') {
    const days = Math.max(0, Math.ceil((Date.parse('2027-05-02T00:00:00+05:30') - Date.now()) / 86400000));
    return {
      text: `🧬 <b>EXAM TARGET: NEET — ${title}</b>\n━━━━━━━━━━━━━━━━━━\n🔥 <b>${days} Days Left</b> for NEET UG 2027!\nCommands: <code>/neetdays</code> · <code>/yakeen</code> · <code>/formulasheet</code> · <code>/shortnotes</code>`,
      reply_markup: { inline_keyboard: [[{ text: '📢 Yakeen Syllabus', callback_data: 'ykpro:home' }], backRow] },
    };
  }
  if (section === 'premium') {
    const miniUrl = await getEnv('MINIAPP_URL', '');
    const rows = [];
    if (miniUrl) rows.push([{ text: '🎓 Launch ELISHA Academy Pro', web_app: { url: miniUrl } }]);
    rows.push(backRow);
    return {
      text: `✨ <b>PREMIUM &amp; ACADEMY PRO — ${title}</b>\n━━━━━━━━━━━━━━━━━━\n• <b>19,382+ Question Bank</b> + <b>4X Local NCERT Prep Vault</b> + <b>CBT NTA Mock Tests</b> active on Serverless!`,
      reply_markup: { inline_keyboard: rows },
    };
  }
  return renderExactGroupSettingsPanel(chatId, true);
}

// ── 100% COMPLETE 20-PANEL `🎮 More Settings` (Exact Parity with advanced_group_settings.py!) ──
async function renderMoreSettingsBase(chatId, page = 'home') {
  const [g, advRaw, bl, bwRows, bsRows, wtRows, apRows, customCmds] = await Promise.all([
    db.select().from(groups).where(eq(groups.id, chatId)).get().catch(() => null),
    getGroupSettingsMap(chatId),
    db.select().from(bioLinkSettings).where(eq(bioLinkSettings.chatId, chatId)).get().catch(() => null),
    db.select().from(bannedWords).where(eq(bannedWords.chatId, chatId)).all().catch(() => []),
    db.select().from(bannedStickers).where(eq(bannedStickers.chatId, chatId)).all().catch(() => []),
    db.select().from(wordTriggers).where(eq(wordTriggers.chatId, chatId)).all().catch(() => []),
    db.select().from(approvedMembers).where(eq(approvedMembers.chatId, chatId)).all().catch(() => []),
    kv.get(CUSTOM_CMDS_KEY(chatId)).catch(() => null),
  ]);

  const v = hydrateAdvSettings(advRaw);
  const title = escapeHtml(g?.title || `Group ${chatId}`);
  const backHome = [{ text: '⬅️ Back', callback_data: `adv:${chatId}:page:home` }];

  if (page === 'home') {
    return {
      text:
        `🎮 <b>More Settings — ${title}</b>\n` +
        `<code>${chatId}</code>\n` +
        '━━━━━━━━━━━━━━━━━━\n' +
        'Extra group protections &amp; Bio Link Detector.\nAll changes are saved per group and work from DM or Group.',
      reply_markup: {
        inline_keyboard: [
          [
            { text: '🖼 MEDIA', callback_data: `adv:${chatId}:page:media` },
            { text: '🔤 ALPHABETS', callback_data: `adv:${chatId}:page:alpha` },
          ],
          [
            { text: '🔞 ADULT FILTER', callback_data: `adv:${chatId}:page:adult` },
            { text: '📏 MESSAGE LENGTH', callback_data: `adv:${chatId}:page:length` },
          ],
          [
            { text: '🔔 TAG LIMIT', callback_data: `adv:${chatId}:page:tags` },
            { text: '↪️ FORWARDS', callback_data: `adv:${chatId}:page:forwards` },
          ],
          [
            { text: '🗑 DELETING MESSAGES', callback_data: `adv:${chatId}:page:delete` },
            { text: '📣 CHANNEL POSTS', callback_data: `adv:${chatId}:page:channel` },
          ],
          [
            { text: '🔎 CHECKS & BIO LINK', callback_data: `adv:${chatId}:page:checks` },
            { text: '☷ TOPIC', callback_data: `adv:${chatId}:page:topic` },
          ],
          [
            { text: '🚫 BANNED WORDS', callback_data: `adv:${chatId}:page:words` },
            { text: '🔐 BLOCKS', callback_data: `adv:${chatId}:page:blocks` },
          ],
          [
            { text: '✈️ PERSONAL COMMANDS', callback_data: `adv:${chatId}:page:commands` },
            { text: '🎭 MAGIC TRIGGERS', callback_data: `adv:${chatId}:page:magic` },
          ],
          [
            { text: '🚨 @ADMIN', callback_data: `adv:${chatId}:page:admin` },
            { text: '🧾 LOG CHANNEL', callback_data: `adv:${chatId}:page:log` },
          ],
          [
            { text: '✍️ PERMISSIONS', callback_data: `adv:${chatId}:page:permissions` },
            { text: '👥 MEMBERS MANAGEMENT', callback_data: `adv:${chatId}:page:members` },
          ],
          [
            { text: '⚡ EASY BUTTONS STUDIO', callback_data: `ebtn:hub:${chatId}` },
            { text: '🚫 STICKER BAN', callback_data: `adv:${chatId}:page:stickers` },
          ],
          [{ text: '⬅️ BACK TO SETTINGS', callback_data: `settings_group:${chatId}` }],
        ],
      },
    };
  }

  if (page === 'media') {
    const items = [
      ['media_photo', '🖼 Photos'], ['media_video', '▶️ Videos'],
      ['media_voice', '🎙 Voice'], ['media_audio', '🎵 Audio'],
      ['media_document', '📎 Files'], ['media_sticker', '🎭 Stickers'],
      ['media_gif', '🎞 GIFs'], ['media_round_video', '⚪ Video Notes'],
      ['media_contact', '👤 Contacts'], ['media_location', '📍 Location'],
      ['media_poll', '📊 Polls'],
    ];
    const kb = [];
    for (let i = 0; i < items.length; i += 2) {
      kb.push(items.slice(i, i + 2).map(([k, lbl]) => ({ text: `${lbl}: ${v[k] ? '✅' : '🚫'}`, callback_data: `adv:${chatId}:tog:${k}:media` })));
    }
    kb.push(backHome);
    return { text: `🖼 <b>MEDIA CONTROLS — ${title}</b>\nTap any media type to Allow (✅) or Block (🚫):`, reply_markup: { inline_keyboard: kb } };
  }

  if (page === 'alpha') {
    const items = [
      ['alpha_arabic', 'Arabic'], ['alpha_cyrillic', 'Cyrillic'],
      ['alpha_cjk', 'Chinese/JP'], ['alpha_korean', 'Korean'],
      ['alpha_latin', 'Latin/English'], ['alpha_devanagari', 'Hindi/Devanagari'],
    ];
    const kb = [];
    for (let i = 0; i < items.length; i += 2) {
      kb.push(items.slice(i, i + 2).map(([k, lbl]) => ({ text: `${lbl}: ${v[k] ? '✅' : '🚫'}`, callback_data: `adv:${chatId}:tog:${k}:alpha` })));
    }
    kb.push(backHome);
    return { text: `🔤 <b>ALPHABET FILTER — ${title}</b>`, reply_markup: { inline_keyboard: kb } };
  }

  if (page === 'adult') {
    return {
      text: `🔞 <b>ADULT FILTER — ${title}</b>`,
      reply_markup: {
        inline_keyboard: [
          [{ text: `🔞 ADULT PHOTO/MEDIA BAN: ${ONOFF(v.adult_media)}`, callback_data: `adv:${chatId}:tog:adult_media:adult` }],
          [{ text: `⚖️ ACTION: ${String(v.adult_media_action || 'ban').toUpperCase()}`, callback_data: `adv:${chatId}:cycle:adult_media_action:adult` }],
          [{ text: `BLOCK ADULT TEXT/LINKS: ${ONOFF(v.adult_filter)}`, callback_data: `adv:${chatId}:tog:adult_filter:adult` }],
          [{ text: `CHECK NAMES TOO: ${ONOFF(v.adult_names)}`, callback_data: `adv:${chatId}:tog:adult_names:adult` }],
          backHome,
        ],
      },
    };
  }

  if (page === 'length') {
    return {
      text: `📏 <b>MESSAGE LENGTH — ${title}</b>`,
      reply_markup: {
        inline_keyboard: [
          [{ text: `MAX LENGTH: ${v.max_length || 'OFF'}`, callback_data: `adv:${chatId}:cycle:max_length:length` }],
          [{ text: `MIN LENGTH: ${v.min_length || 'OFF'}`, callback_data: `adv:${chatId}:cycle:min_length:length` }],
          backHome,
        ],
      },
    };
  }

  if (page === 'tags') {
    return {
      text: `🔔 <b>TAG LIMIT — ${title}</b>`,
      reply_markup: {
        inline_keyboard: [
          [{ text: `MAX @MENTIONS: ${v.max_mentions || 'OFF'}`, callback_data: `adv:${chatId}:cycle:max_mentions:tags` }],
          [{ text: `MAX #HASHTAGS: ${v.max_hashtags || 'OFF'}`, callback_data: `adv:${chatId}:cycle:max_hashtags:tags` }],
          backHome,
        ],
      },
    };
  }

  if (page === 'forwards') {
    return {
      text: `↪️ <b>FORWARDS — ${title}</b>`,
      reply_markup: {
        inline_keyboard: [[{ text: `FORWARDS: ${ALLOW_BAN(v.forwards_allowed)}`, callback_data: `adv:${chatId}:tog:forwards_allowed:forwards` }], backHome],
      },
    };
  }

  if (page === 'delete') {
    return {
      text: `🗑 <b>DELETING SERVICE MESSAGES — ${title}</b>`,
      reply_markup: {
        inline_keyboard: [
          [{ text: `Delete Joined Msgs: ${ONOFF(v.delete_joined)}`, callback_data: `adv:${chatId}:tog:delete_joined:delete` }],
          [{ text: `Delete Left Msgs: ${ONOFF(v.delete_left)}`, callback_data: `adv:${chatId}:tog:delete_left:delete` }],
          [{ text: `Delete Pinned Notices: ${ONOFF(v.delete_pinned)}`, callback_data: `adv:${chatId}:tog:delete_pinned:delete` }],
          [{ text: `Delete Title/Photo Notices: ${ONOFF(v.delete_chat_photo)}`, callback_data: `adv:${chatId}:tog:delete_chat_photo:delete` }],
          [{ text: `Delete /Commands: ${ONOFF(v.delete_commands)}`, callback_data: `adv:${chatId}:tog:delete_commands:delete` }],
          backHome,
        ],
      },
    };
  }

  if (page === 'channel') {
    return {
      text: `📣 <b>CHANNEL POSTS — ${title}</b>`,
      reply_markup: {
        inline_keyboard: [
          [{ text: `BLOCK CHANNEL POSTS: ${ONOFF(v.block_channel_posts)}`, callback_data: `adv:${chatId}:tog:block_channel_posts:channel` }],
          [{ text: `REMOVE CHANNEL AUTO-POSTS: ${ONOFF(v.remove_channel_autoposts)}`, callback_data: `adv:${chatId}:tog:remove_channel_autoposts:channel` }],
          backHome,
        ],
      },
    };
  }

  if (page === 'checks') {
    const bioLtr = await countAllowedLinks(chatId, 'bio');
    const bioOn = Boolean(bl?.enabled);
    return {
      text: `🔎 <b>CHECKS &amp; BIO LINK — ${title}</b>\n\nMember profile checks &amp; Bio Link Detector.\nMembers failing an enabled check have their messages removed (Bio Link Detector auto-mutes only for banned bio link types).\nBio Link Types: <b>${bioLtr.allowed} Allowed</b> · <b>${bioLtr.banned} Banned</b>`,
      reply_markup: {
        inline_keyboard: [
          [{ text: `🧬 BIO LINK DETECTOR: ${ONOFF(bioOn)}`, callback_data: `adv:${chatId}:toggle:bio_link_detector` }],
          [{ text: `🎛 BIO LINK TYPES (Allow/Ban) · ${bioLtr.allowed} Allowed`, callback_data: `ltr:open:bio:${chatId}` }],
          [{ text: `NEED @USERNAME: ${ONOFF(v.need_username)}`, callback_data: `adv:${chatId}:tog:need_username:checks` }],
          [{ text: `NEED PROFILE PHOTO: ${ONOFF(v.need_photo)}`, callback_data: `adv:${chatId}:tog:need_photo:checks` }],
          [{ text: '📣 MUST JOIN CHANNEL: ' + (v.must_join_channel || 'NOT SET'), callback_data: `adv:${chatId}:input:must_join_channel` }],
          [{ text: `NO LINKS IN NAME: ${ONOFF(v.no_name_links)}`, callback_data: `adv:${chatId}:tog:no_name_links:checks` }],
          [{ text: `🛡️ BLOCK ADDING BOTS: ${ONOFF(v.block_adding_bots)}`, callback_data: `adv:${chatId}:tog:block_adding_bots:checks` }],
          backHome,
        ],
      },
    };
  }

  if (page === 'linktypes') {
    const kb = [];
    for (let i = 0; i < LINK_TYPE_ITEMS.length; i += 2) {
      kb.push(
        LINK_TYPE_ITEMS.slice(i, i + 2).map(([k, lbl]) => ({
          text: `${lbl}: ${v[k] ? '✅' : '🚫'}`,
          callback_data: `adv:${chatId}:tog:${k}:linktypes`,
        }))
      );
    }
    kb.push([{ text: '📚 Apply Study-Safe Preset (YouTube ✅)', callback_data: `adv:${chatId}:preset:studysafe` }]);
    kb.push([{ text: '⬅️ Back to Checks', callback_data: `adv:${chatId}:page:checks` }]);
    return {
      text: `🎛 <b>LINK TYPE RULES (ALLOW / BAN) — ${title}</b>\nApplies to Link Filter &amp; Bio-Link Pro:`,
      reply_markup: { inline_keyboard: kb },
    };
  }

  if (page === 'topic') {
    return {
      text: `☷ <b>TOPIC CONTROLS — ${title}</b>`,
      reply_markup: {
        inline_keyboard: [
          [{ text: `LOCK GENERAL TOPIC: ${ONOFF(v.lock_general_topic)}`, callback_data: `adv:${chatId}:tog:lock_general_topic:topic` }],
          backHome,
        ],
      },
    };
  }

  if (page === 'words') {
    const listTxt = bwRows.slice(0, 20).map((r) => `<code>${escapeHtml(r.word)}</code>`).join(', ') || '<i>None</i>';
    return {
      text: `🚫 <b>BANNED WORDS (${bwRows.length}) — ${title}</b>\n${listTxt}`,
      reply_markup: {
        inline_keyboard: [
          [{ text: `BANNED WORDS: ${ONOFF(v.banned_words_enabled)}`, callback_data: `adv:${chatId}:tog:banned_words_enabled:words` }],
          [
            { text: '➕ ADD WORDS', callback_data: `adv:${chatId}:input:add_words` },
            { text: '🗑 CLEAR WORDS', callback_data: `adv:${chatId}:clear:banned_words` },
          ],
          backHome,
        ],
      },
    };
  }

  if (page === 'blocks') {
    return {
      text: `🔐 <b>BLOCKS &amp; SILENT BLOCKLIST — ${title}</b>\nManage silently blocked users &amp; rogue bot shield:`,
      reply_markup: {
        inline_keyboard: [
          [{ text: `🛡️ ANTI-BOT ADD SHIELD: ${ONOFF(v.block_adding_bots)}`, callback_data: `adv:${chatId}:tog:block_adding_bots:blocks` }],
          [{ text: '🔒 Open Silent Blocklist', callback_data: 'sbl:open' }],
          backHome,
        ],
      },
    };
  }

  if (page === 'commands') {
    const cmds = customCmds && typeof customCmds === 'object' ? customCmds : {};
    const keys = Object.keys(cmds);
    const listing = keys.length ? keys.slice(0, 25).map((k) => `• <code>/${escapeHtml(k)}</code> → ${escapeHtml(safeSlice(cmds[k], 40))}`).join('\n') : '<i>Nothing added yet.</i>';
    return {
      text: `✈️ <b>PERSONAL GROUP COMMANDS (${keys.length}) — ${title}</b>\n${listing}\n\nFormat: <code>rules | Be respectful &amp; study hard!</code>`,
      reply_markup: {
        inline_keyboard: [
          [
            { text: '➕ ADD COMMAND', callback_data: `adv:${chatId}:input:add_command` },
            { text: '🗑 CLEAR COMMANDS', callback_data: `adv:${chatId}:clear:custom_commands` },
          ],
          backHome,
        ],
      },
    };
  }

  if (page === 'magic') {
    const listTxt = wtRows.slice(0, 15).map((r) => `• <code>${escapeHtml(r.triggerWord)}</code> → ${r.replyType}`).join('\n') || '<i>None saved</i>';
    return {
      text: `🎭 <b>MAGIC WORD TRIGGERS (${wtRows.length}) — ${title}</b>\n${listTxt}`,
      reply_markup: {
        inline_keyboard: [
          [
            { text: '➕ ADD TRIGGER', callback_data: `adv:${chatId}:input:add_magic` },
            { text: '🗑 CLEAR ALL', callback_data: `adv:${chatId}:clear:magic_triggers` },
          ],
          backHome,
        ],
      },
    };
  }

  if (page === 'stickers') {
    const listTxt = bsRows.slice(0, 15).map((r) => `<code>${escapeHtml(r.setOrId)}</code>`).join(', ') || '<i>None</i>';
    return {
      text: `🚫 <b>BANNED STICKERS (${bsRows.length}) — ${title}</b>\n${listTxt}\n\nReply to any sticker in group with <code>/addstickerban</code> or <code>/delstickerban</code>.`,
      reply_markup: {
        inline_keyboard: [
          [{ text: '🗑 CLEAR BANNED STICKERS', callback_data: `adv:${chatId}:clear:banned_stickers` }],
          backHome,
        ],
      },
    };
  }

  if (page === 'admin') {
    return {
      text: `🚨 <b>@ADMIN REPORT CALL — ${title}</b>\nNotifies admins/owner when members type <code>@admin</code>.`,
      reply_markup: {
        inline_keyboard: [
          [{ text: `🚨 @ADMIN CALL: ${ONOFF(v.admin_call)}`, callback_data: `adv:${chatId}:tog:admin_call:admin` }],
          [{ text: `⏱️ COOLDOWN: ${v.admin_call_cooldown}s`, callback_data: `adv:${chatId}:cycle:admin_call_cooldown:admin` }],
          backHome,
        ],
      },
    };
  }

  if (page === 'log') {
    return {
      text: `🧾 <b>LOG CHANNEL — ${title}</b>\nDestination: <code>${escapeHtml(v.log_channel || 'Not set')}</code>\nSet any channel/group ID where ELISHA is admin.`,
      reply_markup: {
        inline_keyboard: [
          [{ text: '📣 SET LOG CHANNEL', callback_data: `adv:${chatId}:input:log_channel` }],
          [{ text: '🧪 SEND TEST LOG', callback_data: `adv:${chatId}:testlog` }],
          backHome,
        ],
      },
    };
  }

  if (page === 'permissions') {
    const kb = [];
    for (let i = 0; i < PERM_ITEMS.length; i += 2) {
      kb.push(
        PERM_ITEMS.slice(i, i + 2).map(([k, lbl]) => ({
          text: `${lbl}: ${v[k] ? '✅' : '🚫'}`,
          callback_data: `adv:${chatId}:perm:${k}`,
        }))
      );
    }
    kb.push(backHome);
    return {
      text: `✍️ <b>DEFAULT GROUP PERMISSIONS — ${title}</b>\nTap any permission to apply live via Telegram Bot API:`,
      reply_markup: { inline_keyboard: kb },
    };
  }

  if (page === 'members') {
    return {
      text: `👥 <b>MEMBERS MANAGEMENT — ${title}</b>\n• Approved Members: <code>${apRows.length}</code>\n• Warn Limit: <code>${v.warn_limit || 5}</code>`,
      reply_markup: {
        inline_keyboard: [
          [{ text: `⚠️ WARN LIMIT: ${v.warn_limit || 5}`, callback_data: `adv:${chatId}:cycle:warn_limit:members` }],
          [{ text: '🔊 FREE EVERYONE SILENCED WITH /CHUP', callback_data: `adv:${chatId}:members:free` }],
          [{ text: '👻 Scan Deleted Accounts (Railway)', callback_data: `el:ghosts:${chatId}` }],
          backHome,
        ],
      },
    };
  }

  return renderMoreSettingsPage(chatId, 'home');
}

// ── APPLY LIVE GROUP CHAT PERMISSIONS VIA BOT API ──
export async function applyLiveGroupPermissions(chatId, advMap) {
  return api.setChatPermissions({
    use_independent_chat_permissions: true,
    chat_id: chatId,
    permissions: {
      can_send_messages: Boolean(advMap.permission_messages),
      can_send_photos: Boolean(advMap.permission_photos),
      can_send_videos: Boolean(advMap.permission_videos),
      can_send_audios: Boolean(advMap.permission_audio),
      can_send_voice_notes: Boolean(advMap.permission_voice),
      can_send_video_notes: Boolean(advMap.permission_videos),
      can_send_documents: Boolean(advMap.permission_files),
      can_send_polls: Boolean(advMap.permission_polls),
      can_send_other_messages: Boolean(advMap.permission_stickers),
      can_add_web_page_previews: Boolean(advMap.permission_links),
      can_invite_users: Boolean(advMap.permission_invite),
      can_pin_messages: Boolean(advMap.permission_pin),
      can_change_info: Boolean(advMap.permission_change_info),
    },
  }).catch(() => false);
}

// ── CONSUME INTERACTIVE INPUT WIZARDS FOR MORE SETTINGS (Add Words, Add Command, Add Magic, Log Channel, Leave Text) ──
export async function tryConsumeAdvSettingsWizard(msg) {
  if (!msg || !msg.from?.id) return false;
  const uid = msg.from.id;
  const wiz = await kv.get(ADV_WIZ_KEY(uid)).catch(() => null);
  if (!wiz || !wiz.chatId || !wiz.field) return false;
  const raw = (msg.text || '').trim();
  if (!raw || raw.startsWith('/')) return false;

  const cid = Number(wiz.chatId);
  if (!await canApplySettingsInput(cid, uid)) { await clearAdvSettingsWizard(uid); return true; }
  await clearAdvSettingsWizard(uid);

  if (wiz.field === 'add_words') {
    const words = raw.split(/[\n,]+/).map((w) => w.trim().toLowerCase()).filter(Boolean);
    for (const w of words.slice(0, 30)) {
      await safeRun(db.insert(bannedWords).values({ chatId: cid, word: w, createdAt: new Date().toISOString() }).onConflictDoUpdate({ target: [bannedWords.chatId, bannedWords.word], set: { word: w } }));
    }
    await setGroupSetting(cid, 'banned_words_enabled', '1');
    const v = await renderMoreSettingsPage(cid, 'words');
    await api.sendMessage({ chat_id: msg.chat.id, text: `✅ Added <code>${words.length}</code> banned word(s)!\n\n${v.text}`, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  if (wiz.field === 'add_command') {
    const idx = raw.indexOf('|');
    if (idx <= 0) {
      await api.sendMessage({ chat_id: msg.chat.id, text: '⚠️ Use format: <code>rules | Be respectful and study daily!</code>', parse_mode: 'HTML' }).catch(() => {});
      return true;
    }
    const cname = raw.slice(0, idx).trim().replace(/^\//, '').toLowerCase().replace(/[^a-z0-9_]/g, '');
    const creply = raw.slice(idx + 1).trim();
    if (cname && creply) {
      const cur = (await kv.get(CUSTOM_CMDS_KEY(cid)).catch(() => null)) || {};
      cur[cname] = creply;
      await kv.set(CUSTOM_CMDS_KEY(cid), cur).catch(() => {});
    }
    const v = await renderMoreSettingsPage(cid, 'commands');
    await api.sendMessage({ chat_id: msg.chat.id, text: `✅ Saved custom command <code>/${escapeHtml(cname)}</code>!\n\n${v.text}`, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  if (wiz.field === 'add_magic') {
    const idx = raw.indexOf('|');
    if (idx > 0) {
      const k = raw.slice(0, idx).trim().toLowerCase();
      const val = raw.slice(idx + 1).trim();
      if (k && val) {
        await safeRun(db.insert(wordTriggers).values({ chatId: cid, triggerWord: k, replyType: 'text', replyValue: val, updatedAt: nowSec() }).onConflictDoUpdate({ target: [wordTriggers.chatId, wordTriggers.triggerWord], set: { replyType: 'text', replyValue: val, updatedAt: nowSec() } }));
      }
    }
    const v = await renderMoreSettingsPage(cid, 'magic');
    await api.sendMessage({ chat_id: msg.chat.id, text: `✅ Updated Magic Triggers!\n\n${v.text}`, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  if (['log_channel','must_join_channel'].includes(wiz.field)) {
    if (raw !== '0' && !(wiz.field === 'log_channel' ? /^-?\d+$/.test(raw) : /^(?:-?\d+|@[a-zA-Z][a-zA-Z0-9_]{4,})$/.test(raw))) {
      await setAdvSettingsWizard(uid,wiz);
      await api.sendMessage({chat_id:msg.chat.id,text:'Send a valid channel ID'+(wiz.field==='must_join_channel'?' or @username':'')+'. Send 0 to clear.'});
      return true;
    }
    await setGroupSetting(cid,wiz.field,raw==='0'?'':raw);
    const card=await renderMoreSettingsPage(cid,wiz.field==='log_channel'?'log':'checks');
    await api.sendMessage({chat_id:msg.chat.id,text:card.text,parse_mode:'HTML',reply_markup:card.reply_markup});
    return true;
  }
  if (wiz.field === 'leave_text') {
    await setGroupSetting(cid, 'leave_text', raw);
    const v = await renderSettingsSubPanel('leave', cid);
    await api.sendMessage({ chat_id: msg.chat.id, text: `✅ Leave Message text updated!\n\n${v.text}`, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  return false;
}

export async function lookupCustomGroupCommand(chatId, cmdName) {
  const cur = await kv.get(CUSTOM_CMDS_KEY(chatId)).catch(() => null);
  if (!cur || typeof cur !== 'object') return null;
  return cur[String(cmdName || '').toLowerCase()] || null;
}

export async function freeAllChupLockedUsers(chatId) {
  await safeRun(db.delete(chupLocks).where(eq(chupLocks.chatId, chatId)));
}

// Each restriction keeps its action and duration in the same per-group store.
export async function renderMoreSettingsPage(chatId, page = 'home') {
  const card = await renderMoreSettingsBase(chatId, page);
  const raw = await getGroupSettingsMap(chatId);
  const buttons = card.reply_markup.inline_keyboard.flat();
  for (const b of buttons) {
    const parts = (b.callback_data || '').split(':');
    if (parts[2] !== 'tog' || !/^(media_|alpha_|adult_|forwards_allowed|need_|no_name_links|block_channel_posts|remove_channel_autoposts|lock_general_topic)/.test(parts[3])) continue;
    const k = parts[3];
    const action = raw['pun_' + k] || 'delete';
    const minutes = Number(raw['dur_' + k] || 30);
    card.reply_markup.inline_keyboard.splice(-1, 0, [
      {text: k.replace(/_/g,' ') + ' · ' + action, callback_data: 'adv:' + chatId + ':pun:' + k},
      {text: minutes + 'm', callback_data: 'adv:' + chatId + ':dur:' + k},
    ]);
  }
  return card;
}

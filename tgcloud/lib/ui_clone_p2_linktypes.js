import { kv } from 'sdk';
import { api } from './tg_api.js';
import { canManageGroupSettings } from './config.js';

// Exact 20 Categories from app/services/link_type_rules.py (10 rows x 2 buttons)
// [key, shortBtnLabel, humanLabel, defaultChatAllowed, defaultBioAllowed, studySafeAllowed]
export const LINK_CATEGORIES = [
  ['same_group', 'Same Group', 'Same group link', true, true, true],
  ['elisha_bot', 'ELISHA Bot', 'ELISHA Bot / Academy link', true, true, true],
  ['telegram_group', 'TG Group/Ch', 'Telegram group/channel link', false, false, false],
  ['telegram_bot', 'TG Bot', 'Telegram bot link', false, false, false],
  ['youtube', 'YouTube', 'YouTube link', false, false, true],
  ['instagram', 'Instagram', 'Instagram link', false, false, false],
  ['facebook', 'Facebook', 'Facebook link', false, false, false],
  ['whatsapp', 'WhatsApp', 'WhatsApp link', false, false, false],
  ['twitter_x', 'X / Twitter', 'X / Twitter link', false, false, false],
  ['discord', 'Discord', 'Discord invite/link', false, false, false],
  ['tiktok_snap', 'TikTok / Snap', 'TikTok / Snapchat link', false, false, false],
  ['linkedin_threads', 'LinkedIn/Thrd', 'LinkedIn / Threads link', false, false, false],
  ['reddit_pinterest', 'Reddit/Pin/Quo', 'Reddit / Pinterest / Quora', false, false, false],
  ['google_drive', 'Google / Drive', 'Google / Drive / Docs link', false, true, true],
  ['education', 'Edu / Study', 'Education / Study site link', false, true, true],
  ['github_code', 'GitHub / Code', 'GitHub / Coding site link', false, true, true],
  ['shorteners', 'Shorteners', 'URL shortener / tracker', false, false, false],
  ['scam_betting', 'Scam / Betting', 'Scam / Betting / Crypto link', false, false, false],
  ['adult', 'Adult / 18+', 'Adult / 18+ link', false, false, false],
  ['website', 'Other Websites', 'Website link', false, true, false],
];

const LTR_KV_KEY = (scope, chatId) => `elisha:ltr_v100:${scope}:${chatId}`;

function normScope(sc) {
  return String(sc || '').toLowerCase() === 'bio' ? 'bio' : 'chat';
}

export function getDefaultLinkRules(scope = 'chat') {
  const sc = normScope(scope);
  const out = {};
  for (const [k, , , dc, db] of LINK_CATEGORIES) {
    out[k] = sc === 'bio' ? db : dc;
  }
  return out;
}

export function getStudySafeLinkRules() {
  const out = {};
  for (const [k, , , , , ds] of LINK_CATEGORIES) {
    out[k] = ds;
  }
  return out;
}

export async function getLinkTypeRules(chatId, scope = 'chat') {
  const sc = normScope(scope);
  const defaults = getDefaultLinkRules(sc);
  const saved = await kv.get(LTR_KV_KEY(sc, chatId)).catch(() => null);
  if (!saved || typeof saved !== 'object') return defaults;
  return { ...defaults, ...saved };
}

export async function saveLinkTypeRules(chatId, scope, rules) {
  const sc = normScope(scope);
  await kv.set(LTR_KV_KEY(sc, chatId), rules).catch(() => {});
  return rules;
}

export async function countAllowedLinks(chatId, scope = 'chat') {
  const rules = await getLinkTypeRules(chatId, scope);
  let allowed = 0;
  let banned = 0;
  for (const [k] of LINK_CATEGORIES) {
    if (rules[k]) allowed += 1;
    else banned += 1;
  }
  return { allowed, banned };
}

export async function renderLinkTypesPanel(chatId, scope = 'chat') {
  const sc = normScope(scope);
  const rules = await getLinkTypeRules(chatId, sc);
  let allowN = 0;
  let banN = 0;
  for (const [k] of LINK_CATEGORIES) {
    if (rules[k]) allowN += 1;
    else banN += 1;
  }

  const title = sc === 'bio' ? '🎛 <b>Bio Link Types (Allow / Ban)</b>' : '🎛 <b>Chat Link Types (Allow / Ban)</b>';
  const crumb = sc === 'bio' ? '<i>More Settings › Checks &amp; Bio Link › Link Types</i>' : '<i>Anti-Spam › Link Restrictions › Link Types</i>';
  const hint =
    sc === 'bio'
      ? '<i>Tap any platform below to allow (✅) or ban (🚫) in member Telegram bios.</i>'
      : '<i>Tap any platform below to allow (✅) or ban (🚫) in group messages.</i>';

  const text =
    `${title}\n` +
    `${crumb}\n` +
    '━━━━━━━━━━━━━━━━━━━━\n' +
    `Allowed: <b>${allowN}/20</b> · Banned: <b>${banN}/20</b>\n` +
    hint;

  const rows = [];
  let pair = [];
  for (const [key, btnLbl] of LINK_CATEGORIES) {
    const mark = rules[key] ? '✅' : '🚫';
    pair.push({ text: `${mark} ${btnLbl}`, callback_data: `ltr:tog:${sc}:${chatId}:${key}` });
    if (pair.length === 2) {
      rows.push(pair);
      pair = [];
    }
  }
  if (pair.length) rows.push(pair);

  rows.push([
    { text: '✅ Allow All', callback_data: `ltr:pre:${sc}:${chatId}:allow_all` },
    { text: '🚫 Ban All', callback_data: `ltr:pre:${sc}:${chatId}:ban_all` },
  ]);
  rows.push([
    { text: '🎓 Study Safe', callback_data: `ltr:pre:${sc}:${chatId}:study_safe` },
    { text: '↺ Default', callback_data: `ltr:pre:${sc}:${chatId}:default` },
  ]);

  if (sc === 'bio') {
    rows.push([{ text: '◀️ Back to Checks & Bio Link', callback_data: `adv:${chatId}:page:checks` }]);
  } else {
    rows.push([
      { text: '◀️ Back to Link Restrictions', callback_data: `link_settings:${chatId}:open` },
      { text: '🏠 Dashboard', callback_data: `settings_group:${chatId}` },
    ]);
  }

  return { text, reply_markup: { inline_keyboard: rows } };
}

export async function handleLinkTypeRulesCallback(cq) {
  const data = String(cq.data || '');
  if (!data.startsWith('ltr:')) return false;

  const parts = data.split(':');
  if (parts.length < 4) return true;
  const action = parts[1];
  const sc = normScope(parts[2]);
  const chatId = Number(parts[3] || 0);
  const uid = cq.from?.id || 0;

  if (!chatId || !(await canManageGroupSettings(chatId, uid))) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Admin with Change Group Info required!', show_alert: true }).catch(() => {});
    return true;
  }

  if (action === 'open') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
  } else if (action === 'tog' && parts[4]) {
    const catKey = parts[4];
    const rules = await getLinkTypeRules(chatId, sc);
    rules[catKey] = !Boolean(rules[catKey]);
    await saveLinkTypeRules(chatId, sc, rules);
    const meta = LINK_CATEGORIES.find((c) => c[0] === catKey);
    await api.answerCallbackQuery({
      callback_query_id: cq.id,
      text: `${meta ? meta[1] : catKey}: ${rules[catKey] ? '✅ Allowed' : '🚫 Banned'}`,
    }).catch(() => {});
  } else if (action === 'pre' && parts[4]) {
    const preset = parts[4];
    let next = getDefaultLinkRules(sc);
    if (preset === 'allow_all') {
      next = {};
      for (const [k] of LINK_CATEGORIES) next[k] = true;
    } else if (preset === 'ban_all') {
      next = {};
      for (const [k] of LINK_CATEGORIES) next[k] = false;
    } else if (preset === 'study_safe') {
      next = getStudySafeLinkRules();
    }
    await saveLinkTypeRules(chatId, sc, next);
    await api.answerCallbackQuery({
      callback_query_id: cq.id,
      text: `Preset applied: ${preset.replace('_', ' ').toUpperCase()} ✨`,
    }).catch(() => {});
  } else {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
  }

  const v = await renderLinkTypesPanel(chatId, sc);
  await api.editMessageText({
    chat_id: cq.message.chat.id,
    message_id: cq.message.message_id,
    text: v.text,
    parse_mode: 'HTML',
    reply_markup: v.reply_markup,
  }).catch(() => {});
  return true;
}

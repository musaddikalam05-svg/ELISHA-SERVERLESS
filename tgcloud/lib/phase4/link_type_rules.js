import { api, db, kv } from 'sdk';
import { CONFIG, canManageGroupSettings, getEnv, getGroupSetting } from '../config.js';
import { enforceParentLock, NO_ACCESS_ALERT } from '../settings_rbac.js';
import { answer, button, edit, markup } from './shared.js';
const LINK_CATEGORIES = [
  ["same_group", "Same Group", "Same group link", true, true, true],
  ["elisha_bot", "ELISHA Bot", "ELISHA Bot / Academy link", true, true, true],
  ["telegram_group", "TG Group/Ch", "Telegram group/channel link", false, false, false],
  ["telegram_bot", "TG Bot", "Telegram bot link", false, false, false],
  ["youtube", "YouTube", "YouTube link", false, false, true],
  ["instagram", "Instagram", "Instagram link", false, false, false],
  ["facebook", "Facebook", "Facebook link", false, false, false],
  ["whatsapp", "WhatsApp", "WhatsApp link", false, false, false],
  ["twitter_x", "X / Twitter", "X / Twitter link", false, false, false],
  ["discord", "Discord", "Discord invite/link", false, false, false],
  ["tiktok_snap", "TikTok / Snap", "TikTok / Snapchat link", false, false, false],
  ["linkedin_threads", "LinkedIn/Thrd", "LinkedIn / Threads link", false, false, false],
  ["reddit_pinterest", "Reddit/Pin/Quo", "Reddit / Pinterest / Quora", false, false, false],
  ["google_drive", "Google / Drive", "Google / Drive / Docs link", false, true, true],
  ["education", "Edu / Study", "Education / Study site link", false, true, true],
  ["github_code", "GitHub / Code", "GitHub / Coding site link", false, true, true],
  ["shorteners", "Shorteners", "URL shortener / tracker", false, false, false],
  ["scam_betting", "Scam / Betting", "Scam / Betting / Crypto link", false, false, false],
  ["adult", "Adult / 18+", "Adult / 18+ link", false, false, false],
  ["website", "Other Websites", "Website link", false, true, false],
];
const _DOMAIN_RULES = [
  ["adult", ["onlyfans.com", "fansly.com", "pornhub.com", "xvideos.com", "xnxx.com", "xnxx.tv", "xhamster.com", "redtube.com", "youporn.com", "chaturbate.com", "stripchat.com", "brazzers.com", "spankbang.com", "eporner.com", "cam4.com", "bongacams.com", "nhentai.net", "hanime.tv", "rule34.xxx"]],
  ["scam_betting", ["1xbet.com", "betway.com", "stake.com", "parimatch.com", "dafabet.com", "melbet.com", "dream11.com", "mpl.live", "zupee.com", "rummycircle.com", "jungleerummy.com", "winzo.com", "my11circle.com", "a23.com", "binance.com", "bybit.com", "okx.com", "kucoin.com"]],
  ["shorteners", ["bit.ly", "bitly.com", "tinyurl.com", "cutt.ly", "t.co", "rb.gy", "goo.gl", "ow.ly", "is.gd", "t.ly", "clck.ru", "shorturl.at", "rebrand.ly", "v.gd", "tiny.cc", "bl.ink", "s.id", "ln.run", "grabify.link", "iplogger.org", "iplogger.com", "2no.co", "yip.su", "shrinkme.io", "ouo.io", "gplinks.co", "droplink.co", "linkvertise.com", "adf.ly"]],
  ["youtube", ["youtube.com", "youtu.be", "youtube-nocookie.com", "yt.be", "music.youtube.com", "studio.youtube.com"]],
  ["instagram", ["instagram.com", "instagr.am", "ig.me"]],
  ["facebook", ["facebook.com", "fb.com", "fb.watch", "fb.me", "messenger.com", "m.me"]],
  ["whatsapp", ["wa.me", "whatsapp.com", "chat.whatsapp.com", "api.whatsapp.com", "whatsapp.net"]],
  ["twitter_x", ["twitter.com", "x.com", "fxtwitter.com", "vxtwitter.com", "nitter.net"]],
  ["discord", ["discord.gg", "discord.com", "discordapp.com", "discord.new", "dsc.gg", "discord.gift"]],
  ["tiktok_snap", ["tiktok.com", "vm.tiktok.com", "vt.tiktok.com", "snapchat.com", "t.snapchat.com"]],
  ["linkedin_threads", ["linkedin.com", "lnkd.in", "threads.net", "threads.com"]],
  ["reddit_pinterest", ["reddit.com", "redd.it", "pinterest.com", "pin.it", "quora.com", "qr.ae"]],
  ["education", ["scholar.google.com", "scholar.google.co.in", "pw.live", "allen.in", "allen.ac.in", "unacademy.com", "ncert.nic.in", "nta.ac.in", "neet.nta.nic.in", "jeemain.nta.nic.in", "cbse.gov.in", "cbseacademic.nic.in", "vedantu.com", "toppr.com", "byjus.com", "khanacademy.org", "wikipedia.org", "wikimedia.org", "coursera.org", "edx.org", "udemy.com", "arxiv.org", "ncbi.nlm.nih.gov", "pubmed.ncbi.nlm.nih.gov", "britannica.com", "geeksforgeeks.org", "doubtnut.com", "sarthaks.com", "embibe.com", "aakash.ac.in", "motion.ac.in", "competishun.com", "testbook.com", "oliveboard.in"]],
  ["google_drive", ["drive.google.com", "docs.google.com", "forms.gle", "sheets.google.com", "slides.google.com", "sites.google.com", "meet.google.com", "classroom.google.com", "maps.google.com", "maps.app.goo.gl", "google.com", "google.co.in"]],
  ["github_code", ["github.com", "githubusercontent.com", "github.io", "gitlab.com", "bitbucket.org", "stackoverflow.com", "stackexchange.com", "replit.com", "codepen.io", "jsfiddle.net", "kaggle.com", "huggingface.co", "pypi.org", "npmjs.com", "docs.python.org"]],
];
const _SCAM_KEYWORD_RE = new RegExp("(?:free[-_ ]?(?:robux|nitro|spin|gift|money|crypto|airdrop|bonus|claim|reward)|wallet[-_ ]?connect|seed[-_ ]?phrase|kyc[-_ ]?update|claim[-_ ]?now|grabify|iplogger|telegram[-_ ]?hack|mod[-_ ]?apk|1xbet|betway|parimatch|rummy)", 'i');
const _TG_URL_RE = new RegExp("^(?:https?://|www\\.)?(?:t|telegram|tx)\\.(?:me|dog)(?:/([^/?#&\\s]+)(?:/([^/?#&\\s]+))?(?:/[^?#\\s]*)?)?(?:\\?([^#\\s]*))?", 'i');
const _URL_CANDIDATE_RE = new RegExp("(?:https?://[^\\s<>\\\"')\\]}]+|www\\.[^\\s<>\\\"')\\]}]+|(?:t|telegram|tx)\\.(?:me|dog)/[^\\s<>\\\"')\\]}]+|\\b(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\\.)+(?:com|net|org|in|io|me|co|gg|xyz|site|online|live|app|dev|link|ly|to|info|biz|edu|gov|ai|pro|store|tech|top|cloud|blog|club|fun|work|world|website|tv|cc|social|media|news|shop|today|life|chat|academy|school|digital|agency|support|services|team|zone|network|company|group|business|finance|market|crypto|wiki|icu|pw|tk|ml|ga|cf|gq|gl|be|am|at|id|vc|su|is|gd|gy|ru|it|ae|nic\\.in|ac\\.in|co\\.in|edu\\.in|gov\\.in)(?:/[^\\s<>\\\"')\\]}]*)?\\b)", 'gi');
const _RAW_IP_URL_RE = new RegExp("^(?:https?://)?\\d{1,3}(?:\\.\\d{1,3}){3}(?::\\d+)?(?:/|$)", 'i');
const _TG_INVITE_RE = new RegExp("(?:joinchat/|\\+)[a-zA-Z0-9_-]{5,}", 'i');


const labels = new Map(LINK_CATEGORIES.map(([key, short, label]) => [key, { short, label }]));
const normScope = scope => String(scope).trim().toLowerCase() === 'bio' ? 'bio' : 'chat';
const trimUrl = url => String(url || '').trim().replace(/[.,);!?\]}>'"]+$/, '');
const hostOf = url => trimUrl(url).toLowerCase().replace(/^[a-z0-9+.-]+:\/\//, '').split(/[/?#]/)[0].split('@').at(-1).split(':')[0].replace(/^www\.|^\.+|\.+$/g, '');
const onDomain = (host, domain) => host === domain || host.endsWith('.' + domain);
const inviteHash = url => String(url || '').match(/(?:t|telegram|tx)\.(?:me|dog)\/(?:\+|joinchat\/)([a-z0-9_-]{5,})/i)?.[1] || '';
const ruleKey = (scope, chatId) => `elisha:ltr_v100:${scope}:${chatId}`;
const bindings = (chatId, scope) => ({ ':c': chatId, ':s': normScope(scope) });
const presets = {
  allow_all: '✅ All 20 link types ALLOWED',
  ban_all: '🚫 All 20 link types BANNED',
  study_safe: '🎓 Study Safe preset applied (Same Group, ELISHA Bot, YT, Edu, Drive, GitHub allowed)',
  default: '↺ Default link rules restored (Same Group & ELISHA Bot allowed)',
};

export async function getLinkTypeRules(chatId, scope = 'chat') {
  const sc = normScope(scope);
  const legacy = await kv.get(ruleKey(sc, chatId)).catch(() => null);
  const rules = Object.fromEntries(LINK_CATEGORIES.map(([key, , , chat, bio]) => [key, legacy?.[key] ?? (sc === 'bio' ? bio : chat)]));
  for (const { category, allowed } of await db.all('SELECT category, allowed FROM phase4_link_rules WHERE chat_id=:c AND scope=:s', bindings(chatId, sc))) {
    if (labels.has(category)) rules[category] = Boolean(allowed);
  }
  return rules;
}

export async function countAllowedLinks(chatId, scope) {
  const allowed = Object.values(await getLinkTypeRules(chatId, scope)).filter(Boolean).length;
  return { allowed, banned: LINK_CATEGORIES.length - allowed };
}

async function toggle(chatId, scope, category) {
  if (!labels.has(category)) return false;
  const current = (await getLinkTypeRules(chatId, scope))[category];
  return Boolean((await db.run(`INSERT INTO phase4_link_rules VALUES (:c,:s,:k,:v)
    ON CONFLICT(chat_id,scope,category) DO UPDATE SET allowed=1-allowed RETURNING allowed`,
  { ...bindings(chatId, scope), ':k': category, ':v': Number(!current) })).rows[0]?.allowed);
}

async function preset(chatId, scope, name) {
  const values = bindings(chatId, scope);
  const rows = LINK_CATEGORIES.map(([key, , , chat, bio, study], index) => {
    values[':k' + index] = key;
    values[':v' + index] = Number(name === 'allow_all' || (name !== 'ban_all' && (name === 'study_safe' ? study : scope === 'bio' ? bio : chat)));
    return `(:c,:s,:k${index},:v${index})`;
  });
  await db.run(`INSERT INTO phase4_link_rules VALUES ${rows.join(',')}
    ON CONFLICT(chat_id,scope,category) DO UPDATE SET allowed=excluded.allowed`, values);
}

export function classifyUrl(raw, { chatId, username, inviteLink, savedInvite, botUsername, extraHosts = [] } = {}) {
  const url = trimUrl(raw);
  const hashes = [inviteHash(inviteLink), inviteHash(savedInvite)].filter(Boolean);
  const tg = url.match(_TG_URL_RE);
  if (tg) {
    const slug = (tg[1] || '').toLowerCase();
    const bots = ['elisha_m_bot', botUsername].filter(Boolean).map(name => name.toLowerCase().replace(/^@/, ''));
    if (slug && bots.includes(slug)) return 'elisha_bot';
    const internal = String(chatId).startsWith('-100') ? String(chatId).slice(4) : '';
    if ((slug === 'c' && internal && tg[2] === internal) || (slug && slug === username?.toLowerCase().replace(/^@/, '')) || hashes.includes(inviteHash(url))) return 'same_group';
    if (slug.startsWith('+') || ['joinchat', 'c', 'addlist', 'boost', 'share'].includes(slug)) return 'telegram_group';
    return slug.endsWith('bot') || /start(?:app|attach)?=/i.test(tg[3] || '') ? 'telegram_bot' : 'telegram_group';
  }
  if (_TG_INVITE_RE.test(url) && /t\.me|telegram|^\+|joinchat/i.test(url)) {
    return hashes.some(hash => url.includes(hash)) ? 'same_group' : 'telegram_group';
  }
  const host = hostOf(url);
  if (['elishaacademy.dpdns.org', ...extraHosts.map(hostOf)].filter(Boolean).some(domain => onDomain(host, domain))) return 'elisha_bot';
  if (_SCAM_KEYWORD_RE.test(url)) return 'scam_betting';
  if (!host || _RAW_IP_URL_RE.test(url)) return 'website';
  if (host === 'goo.gl' && url.toLowerCase().includes('/maps')) return 'google_drive';
  for (const [category, domains] of _DOMAIN_RULES) {
    if (domains.some(domain => onDomain(host, domain))) return category;
  }
  return /\.(?:edu|edu\.in|ac\.in|nic\.in)$/.test(host) ? 'education' : 'website';
}

export function extractLinks(text = '', entities = []) {
  const links = new Map();
  const add = raw => {
    const link = trimUrl(raw);
    if (link && !link.startsWith('@') && !links.has(link.toLowerCase())) links.set(link.toLowerCase(), link);
  };
  let scan = text;
  for (const ent of entities) {
    const span = text.slice(ent.offset, ent.offset + ent.length);
    if (ent.type === 'text_link') add(ent.url);
    if (ent.type === 'url') add(span);
    if (ent.type === 'email' && span) scan = scan.replaceAll(span, ' ');
  }
  scan = scan.replace(/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g, ' ');
  for (const [link] of scan.matchAll(_URL_CANDIDATE_RE)) if (!/^\d+(?:\.\d+)+$/.test(link)) add(link);
  return [...links.values()];
}

export async function checkLinks(chat, text, entities, scope = 'chat', fallbackScam) {
  const links = extractLinks(text, entities);
  if (!links.length && !(scope === 'bio' && _TG_INVITE_RE.test(text))) return null;
  const [rules, miniapp, tunnel, savedInvite, botName, chatInfo] = await Promise.all([
    getLinkTypeRules(chat.id, scope), getEnv('MINIAPP_URL'), getEnv('CF_TUNNEL_HOSTNAME'),
    getGroupSetting(chat.id, 'phase4_saved_invite', ''), getEnv('BOT_USERNAME', CONFIG.botUsername),
    !chat.invite_link && links.some(link => inviteHash(link)) ? api.getChat({ chat_id: chat.id }).catch(() => null) : null,
  ]);
  let first;
  const result = (category, scam) => ({ category, scam, label: labels.get(category).label });
  if (!links.length && scope === 'bio' && _TG_INVITE_RE.test(text)) {
    const hash = inviteHash(savedInvite);
    const category = hash && text.includes(hash) ? 'same_group' : 'telegram_group';
    return rules[category] ? null : result(category, false);
  }
  for (const link of links) {
    const category = classifyUrl(link, {
      chatId: chat.id, username: chat.username, inviteLink: chat.invite_link || chatInfo?.invite_link,
      savedInvite, botUsername: botName, extraHosts: [miniapp, tunnel],
    });
    const same = ['same_group', 'elisha_bot'].includes(category);
    const fallback = !same && Boolean(fallbackScam?.test(link));
    const scam = fallback || ['scam_betting', 'shorteners', 'adult'].includes(category);
    if (fallback && !['scam_betting', 'adult'].includes(category) && !rules.scam_betting) return result('scam_betting', true);
    if (!rules[category]) {
      if (scam) return result(category, true);
      first ??= result(category, false);
    }
  }
  return first || null;
}

export async function renderLinkTypesPanel(chatId, scope) {
  const rules = await getLinkTypeRules(chatId, scope);
  const allowed = Object.values(rules).filter(Boolean).length;
  const title = scope === 'bio'
    ? '🧬 <b>Bio Link Types (Allow / Ban)</b>\n<i>More Settings › Checks &amp; Bio Link › Link Types</i>'
    : '🔗 <b>Link Types (Allow / Ban)</b>\n<i>Anti-Spam › Link Restrictions › Link Types</i>';
  const text = `${title}\n━━━━━━━━━━━━━━━━━━━━\nTap any category to switch <b>ALLOW ✅</b> ↔ <b>BAN 🚫</b>.\n• <b>Same Group</b> &amp; <b>ELISHA Bot</b> are <b>ALLOWED ✅</b> by default.\n• <b>BAN 🚫</b> = Automatically blocked whenever the main guard is ON.\n• <b>Status:</b> <code>${allowed} Allowed</code> · <code>${20 - allowed} Banned</code>`;
  const make = (label, action, arg) => button(label, `ltr:${action}:${scope}:${chatId}:${arg}`);
  const buttons = LINK_CATEGORIES.map(([key, label]) => make(`${rules[key] ? '✅' : '🚫'} ${label}`, 'tog', key));
  const rows = Array.from({ length: 10 }, (_, i) => buttons.slice(i * 2, i * 2 + 2));
  rows.push([make('✅ Allow All', 'pre', 'allow_all'), make('🚫 Ban All', 'pre', 'ban_all')], [make('🎓 Study Safe', 'pre', 'study_safe'), make('↺ Default', 'pre', 'default')]);
  rows.push(scope === 'bio' ? [button('◀️ Back to Checks & Bio Link', `adv:${chatId}:page:checks`)] : [
    button('◀️ Back to Link Restrictions', `link_settings:${chatId}:open`), button('🏠 Dashboard', `settings_group:${chatId}`),
  ]);
  return { text, reply_markup: markup(rows) };
}

export async function handleLinkTypeRulesCallback(cq) {
  const [prefix, action, rawScope, rawChat, arg] = String(cq.data).split(':');
  if (prefix !== 'ltr') return false;
  if (!rawChat) return true;
  const chatId = Number(rawChat);
  const scope = normScope(rawScope);
  if (!Number.isSafeInteger(chatId) || !chatId) await answer(cq, 'Invalid group ID.', true);
  else if (!await canManageGroupSettings(chatId, cq.from?.id)) await answer(cq, NO_ACCESS_ALERT, true);
  else {
    const parent = scope === 'bio' ? ['adv:bio_link_detector', 'Bio Link Detector'] : ['antispam:links', 'Link Restrictions'];
    if (['tog', 'pre'].includes(action) && arg && !await enforceParentLock(cq, chatId, ...parent)) return true;
    if (action === 'tog' && arg) await answer(cq, `${labels.get(arg)?.short || arg}: ${await toggle(chatId, scope, arg) ? '✅ ALLOWED' : '🚫 BANNED'}`);
    else if (action === 'pre' && arg) {
      await preset(chatId, scope, arg);
      await answer(cq, presets[arg] || 'Preset applied!');
    } else await answer(cq);
    if (action === 'open' || (arg && ['tog', 'pre'].includes(action))) {
      const panel = await renderLinkTypesPanel(chatId, scope);
      await edit(cq, panel.text, panel.reply_markup);
    }
  }
  return true;
}

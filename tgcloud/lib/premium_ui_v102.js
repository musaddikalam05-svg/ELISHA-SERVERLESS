import { api as rawApi, kv } from 'sdk';
import { escapeHtml, isOwner } from './config.js';

const PUI_CFG_KEY = 'elisha:pui_v102_cfg';

export const DEFAULT_PUI_CONFIG = {
  enabled: true,
  quotes_enabled: true,
  expandable_long_quotes: true,
  buttons_4color_enabled: true,
  button_emojis_enabled: true,
  emoji_polish_enabled: true,
};

let _memCfg = null;
let _memCfgTs = 0;

export async function getPremiumUiConfig() {
  const now = Date.now();
  if (_memCfg && now - _memCfgTs < 15000) return { ..._memCfg };
  const saved = await kv.get(PUI_CFG_KEY).catch(() => null);
  _memCfg = saved && typeof saved === 'object' ? { ...DEFAULT_PUI_CONFIG, ...saved } : { ...DEFAULT_PUI_CONFIG };
  _memCfgTs = now;
  return { ..._memCfg };
}

export async function updatePremiumUiConfig(patch) {
  const cur = await getPremiumUiConfig();
  const next = { ...cur, ...patch };
  _memCfg = next;
  _memCfgTs = Date.now();
  await kv.set(PUI_CFG_KEY, next).catch(() => {});
  return next;
}

// ==============================================================================
// EXACT v102.3 SMART 4-COLOR BUTTON CLASSIFIER
// ==============================================================================
const RE_QUIZ_OR_PAGE = /^(?:\(?[A-D1-4]\)?[.)]?|•?\s*\d+\s*\/\s*\d+\s*•?)$/i;

const RE_ALWAYS_TRANSPARENT =
  /(?:◀️|⬅️|🏠|🔄|🔁|↺|↩️|\b(?:back|prev|previous|dashboard|home|refresh|switch\s+group|default|skip|all\s+groups|main\s+menu|muted\s+topics|pacing|vibe\s+preset|emoji\s+palette|settings\s*&\s*utility|exam\s+target|leave\s+messages?|auto\s+delet(?:ion|e)|warnings?\s*[·•x×]|general\s*[·•x×]|alphabets?|message\s+length|tag\s+limit|forwards?|topic|log\s+channel|history|details|status|info)\b|\b(?:punishment|duration|scope|mode|audience|delay|engine|chance)\s*:|\blimit\s*\()/i;

const RE_TRANSPARENT_OVERRIDE =
  /\b(?:turn\s+on|turn\s+off|enable\s+all|disable\s+all|allow\s+all|ban\s+all|yes,?\s*delete|delete\s+story|reset\s+stats|clear\s+words|stop\s+broadcast|cancel|close)\b/i;

const RE_STATE_ON = /(?:🟢|(?:^|[:·•\s])on(?:\s*[·•\d]|$))/i;
const RE_STATE_OFF = /(?:🔴|(?:^|[:·•\s])off(?:\s*[·•\d]|$))/i;

const RE_DANGER =
  /(?:🛑|❌|✖️|🗑️|🗑|🔨|👢|⛔|\b(?:cancel|stop|close|turn\s+off|disable|ban\s+all|yes,?\s*delete|delete\s+(?:story|all|now|user|msg|messages?)|deleting\s+messages?|sticker\s+delete\s+mode|sticker\s+ban|banned\s+words?|text\s+filter|blocks?|moderation|remove|clear\s+\w+|reset\s+\w+|revoke|reject|demote|unapprove|leave\s+group|pause\s+\w+)\b|@admin\b|^(?:mute|ban|kick|warn|clear|reset|delete|stop|cancel|close)$)/i;

const RE_SUCCESS =
  /(?:✅|💾|🔓|\b(?:turn\s+on|enable|allow\s+all|approve|unmute|unban|unblock|unwarn|activate|confirm|save|done|accept|verify|restore|grant|claim|send\s+to|study\s+tracker|welcome\s+messages?|engagement|checks\s*&\s*bio\s*link|permissions?|members?\s+management|abhiyaan|add\s+to\s+group)\b|^(?:yes|allow|save|approve|unmute|unban|enable|done)$)/i;

const RE_PRIMARY =
  /(?:🚀|🎛|🧪|👑|✨|\b(?:link\s+types|bio\s+link\s+types|study\s+safe|live\s+4-?color|preview|premium|animated\s+burst|animated\s+reactions|more\s+settings|anti-?spam|quiz\s*&\s*polls?|syllabus\s+lookups?|chatty\s+ai|tagging\s*&\s*broadcast|media|channel\s+posts?|personal\s+commands?|magic\s+triggers?|yakeen|nrts|rts|neet|jee|ncert|physics|chemistry|botany|zoology|broadcast|send\s+day|open\s+|launch\s+|upgrade|practice\s+pass|get\s+the\s+pass|upload\s+|add\s+|edit\s+|rename\s+|regen\s+|promote|manage\s+|schedule|shuru\s+se\s+dekhe|watch\s+from\s+start|must\s+join\s+channel|help\s*&\s*commands|contact\s+owner|easy\s+buttons|studio|poll\s+studio|live\s+quiz|create\s+quiz|promo\s+hub|scholars\s+dm|owner\s+cockpit)\b|^next\b|⏭️|➡️)/i;

export function classifyButtonStyle(btn) {
  if (!btn || typeof btn !== 'object') return null;
  const text = String(btn.text || '').trim();
  if (!text) return null;
  const cb = String(btn.callback_data || '').trim().toLowerCase();

  // 1. Explicit live demo preview buttons
  if (cb.startsWith('pui:demo:')) {
    const tag = cb.split(':').pop();
    return ['success', 'primary', 'danger'].includes(tag) ? tag : null;
  }

  // 1b. Explicit caller-provided style (e.g. /start Add to Group=success, Help=primary)
  if (btn._explicitStyle && ['primary', 'success', 'danger'].includes(btn.style)) {
    return btn.style;
  }

  // 2. Quiz options / pagination / noop -> Transparent Normal
  if (RE_QUIZ_OR_PAGE.test(text) || cb.endsWith(':noop') || ['noop', 'ocm:noop', 'srx:noop'].includes(cb)) {
    return null;
  }

  // 3. Link Types 20-category panel & presets
  if (cb.startsWith('ltr:open:') || cb === 'pui:open' || cb === 'arx:open') return 'primary';
  if (cb.startsWith('ltr:tog:')) return text.startsWith('✅') ? 'success' : null;
  if (cb.startsWith('ltr:pre:')) {
    if (cb.endsWith(':allow_all')) return 'success';
    if (cb.endsWith(':ban_all')) return 'danger';
    if (cb.endsWith(':study_safe')) return 'primary';
    return null;
  }

  // 4. Explicit ON / OFF state toggles
  if (RE_STATE_OFF.test(text)) return 'danger';
  if (RE_STATE_ON.test(text)) return 'success';
  if (text.startsWith('⚪') || text.startsWith('▫️')) return null;

  // 5. Always Transparent Normal (Navigation & subtle config cyclers)
  if (RE_ALWAYS_TRANSPARENT.test(text) && !RE_TRANSPARENT_OVERRIDE.test(text)) {
    return null;
  }

  // 6. Danger (Red)
  if (RE_DANGER.test(text)) return 'danger';

  // 7. Success (Green)
  if (RE_SUCCESS.test(text)) return 'success';

  // 8. WebApp launchers -> Primary Blue
  if (btn.web_app) return 'primary';

  // 9. Primary (Blue)
  if (RE_PRIMARY.test(text)) return 'primary';

  // 10. URL buttons -> Primary Blue
  if (btn.url) return 'primary';

  return null;
}

// ==============================================================================
// EXACT v102.3 SMART 1-EMOJI-PER-BUTTON ENGINE
// ==============================================================================
const BTN_HAS_LEADING_EMOJI_RE = /^\s*(?:\p{Extended_Pictographic}|[\u2300-\u23FF\u2600-\u27BF\u2B00-\u2BFF\u25A0-\u25FF\u2190-\u21FF☰☷≡•✦◈◷➤⌫◉◆])/u;

const SMART_BTN_EMOJI_RULES = [
  [/\b(?:abhiyaan|700\+|topper|rank|leaderboard|richest)\b/i, '🏆'],
  [/\b(?:yakeen)\b/i, '🎯'],
  [/\b(?:nrts|rts|mock|cbt|test\s*series|exam\s*target)\b/i, '📝'],
  [/\b(?:syllabus|ncert|notes|formula|chapter|book|library|pdf)\b/i, '📚'],
  [/\b(?:physics)\b/i, '⚛️'],
  [/\b(?:chem(?:istry)?|organic|inorganic)\b/i, '🧪'],
  [/\b(?:botany|plant)\b/i, '🌿'],
  [/\b(?:zoology|bio(?:logy)?)\b/i, '🧬'],
  [/\b(?:math(?:s|ematics)?)\b/i, '📐'],
  [/\b(?:flashcard|flash\s*quiz|quick\s*fire)\b/i, '⚡'],
  [/\b(?:study\s*tracker|progress|stats|analytics|score|accuracy)\b/i, '📈'],
  [/\b(?:quiz|poll|question|qotd|practice|mcq|drip)\b/i, '📊'],
  [/\b(?:academy|mini\s*app|study\s*safe)\b/i, '🎓'],
  [/\b(?:back|return)\b/i, '◀️'],
  [/\b(?:prev|previous)\b/i, '⬅️'],
  [/\b(?:next|continue|forward)\b/i, '➡️'],
  [/\b(?:dashboard|home|main\s*menu)\b/i, '🏠'],
  [/\b(?:refresh|reload|sync|switch)\b/i, '🔄'],
  [/\b(?:default|reset|restore)\b/i, '↺'],
  [/\b(?:emergency\s*mute|total\s*silence|silence)\b/i, '🚨'],
  [/\b(?:night\s*mode)\b/i, '🌙'],
  [/\b(?:class\s*mode|day\s*mode)\b/i, '☀️'],
  [/\b(?:bio\s*link|checks)\b/i, '🧬'],
  [/\b(?:link\s*types|link\s*restrict|scam\s*link|links?)\b/i, '🔗'],
  [/\b(?:flood|anti-?spam|shield|guard|protect|captcha)\b/i, '🛡️'],
  [/\b(?:qr\s*code)\b/i, '⬛'],
  [/\b(?:banned\s*words?|profanity|bad\s*words?|adult|text\s*filter)\b/i, '🚫'],
  [/\b(?:unmute|unban|unblock|unwarn|unlock)\b/i, '🔓'],
  [/\b(?:mute)\b/i, '🔇'],
  [/\b(?:ban|block)\b/i, '🔨'],
  [/\b(?:kick)\b/i, '👢'],
  [/\b(?:warn)\b/i, '⚠️'],
  [/\b(?:approve|verify|allow)\b/i, '✅'],
  [/\b(?:moderation|admin|promote|demote)\b/i, '🛡️'],
  [/\b(?:punishment|penalty)\b/i, '⚖️'],
  [/\b(?:duration|timer|time|schedule|countdown|delay|cooldown|pacing)\b/i, '⏱️'],
  [/\b(?:cancel|close|reject|no)\b/i, '❌'],
  [/\b(?:stop|pause)\b/i, '🛑'],
  [/\b(?:delete|deleting|remove|clear|trash|clean|wipe)\b/i, '🗑️'],
  [/\b(?:save|confirm|done|accept|yes|apply)\b/i, '✅'],
  [/\b(?:edit|rename|custom|customize)\b/i, '✏️'],
  [/\b(?:add|create|new)\b/i, '➕'],
  [/\b(?:upload|import)\b/i, '📤'],
  [/\b(?:download|export|backup)\b/i, '📥'],
  [/\b(?:send|broadcast|blast|launch|start|play|watch)\b/i, '🚀'],
  [/\b(?:preview|view|inspect|show|see|check|find|search|lookup)\b/i, '👀'],
  [/\b(?:elisha|ai|chatty|bot|engine|smart|doubt)\b/i, '🤖'],
  [/\b(?:welcome)\b/i, '👋'],
  [/\b(?:leave|bye)\b/i, '🚪'],
  [/\b(?:sticker|pack|emoji|reaction|burst|vibe|magic)\b/i, '✨'],
  [/\b(?:video|reel|story|day\s*\d+)\b/i, '🎬'],
  [/\b(?:voice|audio|sound)\b/i, '🎙️'],
  [/\b(?:font|alphabet|text|caption|quote)\b/i, '🔤'],
  [/\b(?:whisper|secret|burn)\b/i, '🕵️'],
  [/\b(?:premium|pro|pass|vip|crown|owner)\b/i, '👑'],
  [/\b(?:store|shop|buy|pay|stars|coupon)\b/i, '🛍️'],
  [/\b(?:member|user|profile|audience|engagement|tag|mention)\b/i, '👥'],
  [/\b(?:permission|access|scope|role)\b/i, '🔑'],
  [/\b(?:topic|forum|thread)\b/i, '📌'],
  [/\b(?:log|history|report|inbox|dm)\b/i, '📋'],
  [/\b(?:setting|config|utility|control|general|menu|option|studio|panel)\b/i, '⚙️'],
  [/\b(?:help|guide|support|info|about)\b/i, 'ℹ️'],
];

function decorateButtonTextWithEmoji(text, { hasCustomIcon = false, style = null, isUrl = false, isWebapp = false } = {}) {
  if (!text || hasCustomIcon) return text;
  const s = String(text).trim();
  if (s.length <= 1 || s.length > 58) return text;
  if (RE_QUIZ_OR_PAGE.test(s) || /^[\d\s.,:%+\-/×x]+$/.test(s)) return text;
  if (BTN_HAS_LEADING_EMOJI_RE.test(s)) return text;

  let emo = '';
  if (isWebapp) emo = '🚀';
  else {
    for (const [re, e] of SMART_BTN_EMOJI_RULES) {
      if (re.test(s)) { emo = e; break; }
    }
  }
  if (!emo) emo = isUrl ? '🔗' : style === 'success' ? '✅' : style === 'danger' ? '🔴' : style === 'primary' ? '✨' : '🔹';
  return `${emo} ${s}`;
}

export function polishReplyMarkup(replyMarkup, cfg) {
  if (!replyMarkup || !Array.isArray(replyMarkup.inline_keyboard)) return replyMarkup;
  if (!cfg || !cfg.enabled) return replyMarkup;

  const newRows = replyMarkup.inline_keyboard.map((row) => {
    if (!Array.isArray(row)) return row;
    return row.map((btn) => {
      if (!btn || typeof btn !== 'object') return btn;
      const out = { ...btn };
      delete out._explicitStyle;
      const st = classifyButtonStyle(btn);
      if (cfg.buttons_4color_enabled) {
        if (st === 'primary' || st === 'success' || st === 'danger') {
          out.style = st;
        } else {
          delete out.style;
        }
      }
      if (cfg.button_emojis_enabled && typeof out.text === 'string') {
        out.text = decorateButtonTextWithEmoji(out.text, {
          hasCustomIcon: Boolean(out.icon_custom_emoji_id),
          style: st,
          isUrl: Boolean(out.url),
          isWebapp: Boolean(out.web_app),
        });
      }
      return out;
    });
  });
  return { ...replyMarkup, inline_keyboard: newRows };
}

// ==============================================================================
// EXACT v102.3 SMART PREMIUM BLOCKQUOTE ENGINE
// ==============================================================================
const TG_HTML_TAG_RE = /<(\/?)([a-zA-Z][a-zA-Z0-9-]*)(?:\s[^<>]*)?>/g;
const DIVIDER_RE = /^[\s━─═\-_*•·.=▬]+$/;
const LEADING_EMOJI_RE = /^(?:<[^>]+>\s*)*(?:\p{Extended_Pictographic}|[\u2600-\u27BF])/u;
const SKIP_RAW_RE = /^(?:\/vsimport\s|https?:\/\/\S+$|\{[\s\S]*\}$|\[[\s\S]*\]$)/i;
const NEVER_EXPANDABLE_RE =
  /(?:protections?\s+active|settings|anti-?spam|dashboard|link\s+restrictions|banned\s+words|flood\s+protection|bio\s+link|checks\s*&|member\s+permissions|moderation|warning\s+status|video\s+story|premium\s+bot\s+look|animated\s+big\s+reactions|smart\s+ai\s+reactions|group\s+status|ultra\s+pro\s+hub)/i;

function isHtmlBalanced(fragment) {
  const stack = [];
  TG_HTML_TAG_RE.lastIndex = 0;
  let m;
  while ((m = TG_HTML_TAG_RE.exec(fragment)) !== null) {
    const isClose = Boolean(m[1]);
    const tag = m[2].toLowerCase();
    if (tag === 'br' || tag === 'hr') continue;
    if (!isClose) stack.push(tag);
    else {
      if (!stack.length || stack[stack.length - 1] !== tag) return false;
      stack.pop();
    }
  }
  return stack.length === 0;
}

function stripTags(s) {
  return String(s || '').replace(/<[^>]+>/g, '').trim();
}

function findHeaderSplitIdx(lines) {
  for (let i = 1; i < Math.min(lines.length, 5); i++) {
    if (DIVIDER_RE.test(lines[i])) return i + 1;
  }
  let idx = 1;
  while (idx < Math.min(lines.length, 3)) {
    const ln = lines[idx].trim();
    const plain = stripTags(ln);
    if ((ln.startsWith('<i>') && ln.endsWith('</i>')) || /^-?\d{5,15}$/.test(plain)) {
      idx += 1;
    } else {
      break;
    }
  }
  return idx;
}

export function formatPremiumQuoteText(text, parseMode, { isCaption = false, hasEntities = false, cfg = DEFAULT_PUI_CONFIG } = {}) {
  if (!text || typeof text !== 'string' || hasEntities || !cfg.enabled || !cfg.quotes_enabled) {
    return { text, parseMode };
  }
  const pmStr = String(parseMode || '').trim().toLowerCase();
  if (pmStr && pmStr !== 'html') return { text, parseMode };

  const stripped = text.trim();
  if (!stripped || SKIP_RAW_RE.test(stripped)) return { text, parseMode };
  const low = stripped.toLowerCase();
  if (low.includes('<blockquote') || low.includes('<pre') || stripped.includes('𝑾𝑬𝑳𝑪𝑶𝑴𝑬 𝑻𝑶 𝑬𝑳𝑰𝑺𝑯𝑨')) {
    return { text, parseMode };
  }

  const maxLimit = isCaption ? 1010 : 4040;
  if (stripped.length > maxLimit - 40) return { text, parseMode };

  if (pmStr === 'html' && !isHtmlBalanced(stripped)) return { text, parseMode };

  const rawLines = stripped.split('\n');
  const lines = pmStr === '' ? rawLines.map((l) => escapeHtml(l)) : rawLines;
  const nonEmpty = lines.filter((l) => l.trim());
  const plainFull = stripTags(stripped);
  if (nonEmpty.length < 3 || plainFull.length < 60) return { text, parseMode };

  const splitIdx = findHeaderSplitIdx(lines);
  const headerLines = lines.slice(0, splitIdx);
  while (headerLines.length && (!headerLines[headerLines.length - 1].trim() || DIVIDER_RE.test(headerLines[headerLines.length - 1]))) {
    headerLines.pop();
  }
  const bodyLines = lines.slice(splitIdx);
  while (bodyLines.length && (!bodyLines[0].trim() || DIVIDER_RE.test(bodyLines[0]))) {
    bodyLines.shift();
  }
  if (!headerLines.length || !bodyLines.length) return { text, parseMode };

  if (pmStr === '') {
    let h0 = headerLines[0].trim();
    if (cfg.emoji_polish_enabled && !LEADING_EMOJI_RE.test(h0)) h0 = `✨ ${h0}`;
    headerLines[0] = `<b>${h0}</b>`;
  } else if (cfg.emoji_polish_enabled && !headerLines[0].includes('<tg-emoji') && !LEADING_EMOJI_RE.test(headerLines[0])) {
    headerLines[0] = `✨ ${headerLines[0]}`;
  }

  const headerPart = headerLines.join('\n').trim();
  const bodyPart = bodyLines.join('\n').trim();
  if (!headerPart || !bodyPart || stripTags(bodyPart).length < 18) return { text, parseMode };
  if (!isHtmlBalanced(headerPart) || !isHtmlBalanced(bodyPart)) return { text, parseMode };

  const nonEmptyBody = bodyLines.filter((l) => l.trim());
  const useExp =
    Boolean(cfg.expandable_long_quotes) &&
    !NEVER_EXPANDABLE_RE.test(plainFull.slice(0, 360)) &&
    (nonEmptyBody.length >= 18 || stripTags(bodyPart).length >= 950);

  const qOpen = useExp ? '<blockquote expandable>' : '<blockquote>';
  const out = `${headerPart}\n${qOpen}${bodyPart}</blockquote>`;
  if (out.length <= maxLimit && isHtmlBalanced(out)) {
    return { text: out, parseMode: 'HTML' };
  }
  return { text, parseMode };
}

// ==============================================================================
// EXACT `/premiumui` (`pui:`) OWNER CONTROL PANEL
// ==============================================================================
export async function renderPremiumUiStudio() {
  const cfg = await getPremiumUiConfig();
  const on = (b) => (b ? '🟢 ON' : '🔴 OFF');
  const text =
    '👑 <b>ELISHA PREMIUM BOT LOOK STUDIO (v102.3)</b>\n' +
    '<i>Smart 4-Color Buttons · Smart Open Quotes · Animated Reactions</i>\n' +
    '━━━━━━━━━━━━━━━━━━━━━━\n' +
    `⚡ <b>Master Premium UI:</b> ${on(cfg.enabled)}\n` +
    `💬 <b>Open Quotes (&lt;blockquote&gt;):</b> ${on(cfg.quotes_enabled)}\n` +
    `📂 <b>Expandable (Huge Text Only 18+ lines):</b> ${on(cfg.expandable_long_quotes)}\n` +
    `🎨 <b>4-Color Smart Buttons:</b> ${on(cfg.buttons_4color_enabled)}\n` +
    '   • Transparent Normal · Success (Green) · Primary (Blue) · Danger (Red)\n' +
    `🧩 <b>Smart Button Emojis (1/btn):</b> ${on(cfg.button_emojis_enabled)}\n` +
    `✨ <b>Emoji Header Polish:</b> ${on(cfg.emoji_polish_enabled)}`;

  const kb = [
    [{ text: cfg.enabled ? '🔴 Turn Master OFF' : '🟢 Turn Master ON', callback_data: 'pui:tog:enabled' }],
    [
      { text: `💬 Quotes: ${cfg.quotes_enabled ? 'ON' : 'OFF'}`, callback_data: 'pui:tog:quotes_enabled' },
      { text: `📂 Expandable: ${cfg.expandable_long_quotes ? 'ON' : 'OFF'}`, callback_data: 'pui:tog:expandable_long_quotes' },
    ],
    [
      { text: `🎨 4-Color Buttons: ${cfg.buttons_4color_enabled ? 'ON' : 'OFF'}`, callback_data: 'pui:tog:buttons_4color_enabled' },
      { text: `🧩 Btn Emojis: ${cfg.button_emojis_enabled ? 'ON' : 'OFF'}`, callback_data: 'pui:tog:button_emojis_enabled' },
    ],
    [{ text: `✨ Header Emojis: ${cfg.emoji_polish_enabled ? 'ON' : 'OFF'}`, callback_data: 'pui:tog:emoji_polish_enabled' }],
    [
      { text: '🧪 Live 4-Color Preview', callback_data: 'pui:preview' },
      { text: '⬅️ Back to Menu', callback_data: 'mpro:home' },
    ],
  ];
  return { text, reply_markup: { inline_keyboard: kb } };
}

export async function handlePremiumUiCallback(cq) {
  const data = String(cq.data || '');
  if (!data.startsWith('pui:')) return false;
  const uid = cq.from?.id || 0;
  if (!(await isOwner(uid))) {
    await rawApi.answerCallbackQuery({ callback_query_id: cq.id, text: '🔒 Owner-only control.', show_alert: true }).catch(() => {});
    return true;
  }

  const parts = data.split(':');
  const act = parts[1] || '';

  if (act === 'demo') {
    await rawApi.answerCallbackQuery({ callback_query_id: cq.id, text: `Button style: ${String(parts[2] || 'normal').toUpperCase()} ✨` }).catch(() => {});
    return true;
  }

  if (act === 'preview') {
    await rawApi.answerCallbackQuery({ callback_query_id: cq.id, text: 'Sending live 4-color + open quote preview ✨' }).catch(() => {});
    const cfg = await getPremiumUiConfig();
    const previewRm = polishReplyMarkup(
      {
        inline_keyboard: [
          [
            { text: '◀️ Transparent Normal', callback_data: 'pui:demo:normal' },
            { text: '✅ Success (Green)', callback_data: 'pui:demo:success' },
          ],
          [
            { text: '🚀 Primary (Blue)', callback_data: 'pui:demo:primary' },
            { text: '🛑 Danger (Red)', callback_data: 'pui:demo:danger' },
          ],
        ],
      },
      cfg
    );
    const { text: pTxt, parseMode: pPm } = formatPremiumQuoteText(
      '✨ <b>ELISHA Premium Look — Live Preview (v102.3)</b>\n' +
        '<i>Smart 4-Color Buttons · Smart Open Quotes · Reactions</i>\n' +
        '━━━━━━━━━━━━━━━━━━━━\n' +
        '• <b>Transparent Normal:</b> Back, Dashboard &amp; clean menu tiles.\n' +
        '• <b>Success (Green):</b> ON, Allow, Save, Approve, Unmute.\n' +
        '• <b>Primary (Blue):</b> Key CTAs, Link Types, Studio, Open App.\n' +
        '• <b>Danger (Red):</b> Cancel, Stop, OFF, Delete, Ban, Kick.',
      'HTML',
      { cfg }
    );
    await rawApi.sendMessage({
      chat_id: cq.message.chat.id,
      text: pTxt,
      parse_mode: pPm || 'HTML',
      reply_markup: previewRm,
    }).catch(() => {});
    return true;
  }

  if (act === 'tog' && parts[2] && Object.prototype.hasOwnProperty.call(DEFAULT_PUI_CONFIG, parts[2])) {
    const cur = await getPremiumUiConfig();
    const nv = !Boolean(cur[parts[2]]);
    await updatePremiumUiConfig({ [parts[2]]: nv });
    await rawApi.answerCallbackQuery({ callback_query_id: cq.id, text: nv ? '🟢 ON' : '🔴 OFF' }).catch(() => {});
  } else {
    await rawApi.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
  }

  const v = await renderPremiumUiStudio();
  const cfg = await getPremiumUiConfig();
  const { text: qTxt, parseMode: qPm } = formatPremiumQuoteText(v.text, 'HTML', { cfg });
  await rawApi.editMessageText({
    chat_id: cq.message.chat.id,
    message_id: cq.message.message_id,
    text: qTxt,
    parse_mode: qPm || 'HTML',
    reply_markup: polishReplyMarkup(v.reply_markup, cfg),
  }).catch(() => {});
  return true;
}

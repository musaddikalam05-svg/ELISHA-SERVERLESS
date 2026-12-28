import { api as rawApi, kv } from 'sdk';
import { shieldedMemberAction } from './phase4/moderation_shield.js';
import { formatPremiumQuoteText, getPremiumUiConfig, polishReplyMarkup } from './premium_ui_v102.js';

const TEXT_METHODS = new Set(['sendMessage', 'editMessageText']);
const CAPTION_METHODS = new Set(['editMessageCaption', 'sendPhoto', 'sendVideo', 'sendDocument', 'sendAnimation']);
const MARKUP_ONLY_METHODS = new Set(['editMessageReplyMarkup']);


const LOG_SEND_METHODS = new Set(['sendMessage', 'sendPhoto', 'sendVideo', 'sendDocument', 'sendPoll', 'sendAnimation']);

async function trackGroupBotMessage(methodName, params, res) {
  if (!LOG_SEND_METHODS.has(methodName)) return;
  const cid = Number(params?.chat_id || res?.chat?.id || 0);
  const mid = Number(res?.message_id || 0);
  if (cid >= 0 || !mid) return;
  const rawTxt = String(params?.text || params?.caption || params?.question || methodName.replace('send', '')).replace(/<[^>]+>/g, '').replace(/\s+/g, ' ').trim();
  const key = `elisha:bot_msgs:${cid}`;
  const list = (await kv.get(key).catch(() => null)) || [];
  const next = [{ id: mid, text: rawTxt.slice(0, 64) || 'Media / message', ts: Math.floor(Date.now() / 1000) }, ...(Array.isArray(list) ? list.filter((x) => Number(x.id) !== mid) : [])].slice(0, 25);
  await kv.set(key, next, { ttl: 86400 * 7 }).catch(() => {});
}

async function callPolished(methodName, params) {
  if (!params || typeof params !== 'object') {
    return await rawApi[methodName](params);
  }
  const cfg = await getPremiumUiConfig();
  if (!cfg.enabled) {
    const r0 = await rawApi[methodName](params);
    await trackGroupBotMessage(methodName, params, r0).catch(() => {});
    return r0;
  }

  const next = { ...params };
  let modified = false;

  if (next.reply_markup && Array.isArray(next.reply_markup.inline_keyboard)) {
    next.reply_markup = polishReplyMarkup(next.reply_markup, cfg);
    modified = true;
  }

  if (TEXT_METHODS.has(methodName) && typeof next.text === 'string' && !next.entities) {
    const res = formatPremiumQuoteText(next.text, next.parse_mode, { isCaption: false, hasEntities: false, cfg });
    if (res.text !== next.text || res.parseMode !== next.parse_mode) {
      next.text = res.text;
      if (res.parseMode) next.parse_mode = res.parseMode;
      modified = true;
    }
  } else if (CAPTION_METHODS.has(methodName) && typeof next.caption === 'string' && !next.caption_entities) {
    const res = formatPremiumQuoteText(next.caption, next.parse_mode, { isCaption: true, hasEntities: false, cfg });
    if (res.text !== next.caption || res.parseMode !== next.parse_mode) {
      next.caption = res.text;
      if (res.parseMode) next.parse_mode = res.parseMode;
      modified = true;
    }
  }

  if (!modified) {
    const r1 = await rawApi[methodName](params);
    await trackGroupBotMessage(methodName, params, r1).catch(() => {});
    return r1;
  }

  try {
    const r2 = await rawApi[methodName](next);
    await trackGroupBotMessage(methodName, next, r2).catch(() => {});
    return r2;
  } catch (err) {
    const msg = String(err?.message || err || '').toLowerCase();
    if (msg.includes('message is not modified')) throw err;
    // Automatic zero-crash fallback stripping both quotes and custom button styles!
    const safeParams = { ...params };
    if (safeParams.reply_markup && Array.isArray(safeParams.reply_markup.inline_keyboard)) {
      safeParams.reply_markup = {
        ...safeParams.reply_markup,
        inline_keyboard: safeParams.reply_markup.inline_keyboard.map((row) =>
          Array.isArray(row)
            ? row.map((b) => {
                if (!b || typeof b !== 'object') return b;
                const clean = { ...b };
                delete clean.style;
                delete clean._explicitStyle;
                return clean;
              })
            : row
        ),
      };
    }
    const r3 = await rawApi[methodName](safeParams);
    await trackGroupBotMessage(methodName, safeParams, r3).catch(() => {});
    return r3;
  }
}

export const api = new Proxy(rawApi, {
  get(target, prop) {
    if (['banChatMember', 'unbanChatMember', 'restrictChatMember'].includes(prop)) return shieldedMemberAction(prop);
    if (typeof prop === 'string' && (TEXT_METHODS.has(prop) || CAPTION_METHODS.has(prop) || MARKUP_ONLY_METHODS.has(prop))) {
      return (params) => callPolished(prop, params);
    }
    return target[prop];
  },
});

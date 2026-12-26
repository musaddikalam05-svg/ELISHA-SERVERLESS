import { cache } from 'sdk';
import { api } from './tg_api.js';
import { escapeHtml, getGroupSetting, parseBoolSetting, setGroupSetting } from './config.js';

const KEYWORD_REACTIONS = [
  [/\b(?:congrats|congratulations|cleared|rank|topper|selected|yay|party|woohoo)\b/i, ['🎉', '🔥', '🏆', '👏']],
  [/\b(?:thanks|thank you|thx|shukriya|dhanyawad|helpful|awesome|legend|op|mast)\b/i, ['❤️', '🙏', '🔥', '🥰']],
  [/\b(?:haha|hehe|lol|lmao|rofl|funny|joke|bro|bhai)\b/i, ['😂', '🤣', '😁']],
  [/\b(?:physics|chemistry|biology|ncert|neet|jee|mock|test|revision|study|formula)\b/i, ['🔥', '⚡', '🤓', '💯', '👍']],
  [/\b(?:sad|cry|depressed|tired|stress|tension|fail|hard)\b/i, ['🤗', '❤️', '🙏']],
  [/\b(?:good morning|gm|good night|gn|subah|raat)\b/i, ['✨', '❤️', '🌙', '☀️']],
];
const FALLBACK_EMOJIS = ['👍', '🔥', '✨', '⚡', '👏', '❤️'];

export async function maybeReactToGroupMessage(msg) {
  if (!msg || !msg.chat || !msg.message_id || msg.from?.is_bot) return;
  const chatId = msg.chat.id;
  const threadId = msg.message_thread_id || 0;
  const text = (msg.text || msg.caption || '').trim();
  if (!text || text.startsWith('/') || text.length < 4) return;

  const enabled = parseBoolSetting(await getGroupSetting(chatId, 'smart_reactions_enabled', '0'), false);
  if (!enabled) return;
  if (threadId && parseBoolSetting(await getGroupSetting(chatId, `smart_reactions_mute_topic_${threadId}`, '0'), false)) return;

  // Per-chat + per-user organic cooldown (don't spam every message!)
  const chatCool = await cache.add(`sr_chat:${chatId}`, 1, { ttl: 45 }).catch(() => false);
  if (!chatCool) return;
  const userCool = await cache.add(`sr_usr:${chatId}:${msg.from?.id || 0}`, 1, { ttl: 120 }).catch(() => false);
  if (!userCool) return;

  let pool = null;
  for (const [re, emojis] of KEYWORD_REACTIONS) {
    if (re.test(text)) {
      pool = emojis;
      break;
    }
  }
  // Only react on keyword hit OR long interesting messages (>= 40 chars)
  if (!pool) {
    if (text.length < 40) return;
    pool = FALLBACK_EMOJIS;
  }

  const chosen = pool[Math.floor(Math.random() * pool.length)];
  await api.setMessageReaction({
    chat_id: chatId,
    message_id: msg.message_id,
    reaction: [{ type: 'emoji', emoji: chosen }],
  }).catch(() => {});
}

export async function renderSmartReactionsPanel(chatId, title = 'Group', threadId = 0) {
  const on = parseBoolSetting(await getGroupSetting(chatId, 'smart_reactions_enabled', '0'), false);
  const topicMuted = threadId
    ? parseBoolSetting(await getGroupSetting(chatId, `smart_reactions_mute_topic_${threadId}`, '0'), false)
    : false;
  return {
    text:
      `✨ <b>SMART REACTIONS PRO — ${escapeHtml(title)}</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Group Reactions:</b> ${on ? '🟢 ON' : '⚪ OFF'}\n` +
      `• <b>Current Topic (${threadId || 'General'}):</b> ${topicMuted ? '🔇 Muted' : '🔊 Active'}\n` +
      '• <b>Cooldown:</b> <code>45s chat / 120s user</code> (organic &amp; non-spammy)',
    reply_markup: {
      inline_keyboard: [
        [
          { text: on ? '🔴 Turn OFF' : '🟢 Turn ON', callback_data: `sr:tog:${chatId}:${threadId}` },
          { text: topicMuted ? '🔊 Unmute Topic' : '🔇 Mute Topic', callback_data: `sr:top:${chatId}:${threadId}` },
        ],
      ],
    },
  };
}

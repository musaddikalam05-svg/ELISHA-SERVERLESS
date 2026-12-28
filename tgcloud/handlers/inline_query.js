import { protectUpdate } from '../lib/runtime_ready.js';
import { inlineSeriesArticle } from '../lib/native_inline_series.js';
import { inlinePrivacyArticles } from '../lib/native_inline_privacy.js';
import { getModeBool } from '../lib/native_modes_settings.js';
import { isPowerEnabled } from '../lib/power.js';
import { api } from '../lib/tg_api.js';
import { CONFIG, escapeHtml } from '../lib/config.js';
import { inlineAskArticle, inlineMcqArticles } from '../lib/native_inline.js';
import { getUpcomingTestIndex, renderYakeenTestView, YAKEEN_TESTS } from '../lib/yakeen_planner.js';
import { isSilentlyBlocked } from '../lib/owner_tools.js';

function plannerArticle() {
  const index = getUpcomingTestIndex();
  const planner = renderYakeenTestView(index);
  return {
    type: 'article',
    id: 'yakeen_next',
    title: '📅 Upcoming Yakeen 2.0 Test & Syllabus',
    description: 'Next scheduled test (' + YAKEEN_TESTS[index].date + ')',
    input_message_content: { message_text: planner.text, parse_mode: 'HTML' },
  };
}

async function handleUpdate (iq) {
  if (!await isPowerEnabled()) return;
  if (!await getModeBool('inline_mode')) return;
  if (typeof iq.id !== 'string') return;
  if (!iq.from?.id) { await emptyInline(iq); return; }
  const q = String(iq.query || '').trim();
  const uid = iq.from?.id || 0;
  if (await isSilentlyBlocked(uid)) return;

  if (!q) {
    const me = await api.getMe().catch(() => null);
    const bot = '@' + escapeHtml(me?.username || CONFIG.botUsername);
    const guide = [
      '⚡ <b>' + bot + ' INLINE SUITE</b>',
      '━━━━━━━━━━━━━━━━━━',
      '• 🔥 <b>Whisper:</b> <code>' + bot + ' @user secret msg</code>',
      '• 🪪 <b>Name History:</b> <code>' + bot + ' name @user</code>',
      '• 📜 <b>Chat History:</b> <code>' + bot + ' history @user 7d</code>',
      '• 🧠 <b>Ask AI:</b> <code>' + bot + ' ask your question</code>',
      '• 🎯 <b>NEET/JEE MCQ:</b> <code>' + bot + ' quiz biology</code>',
    ].join('\n');
    await api.answerInlineQuery({
      inline_query_id: iq.id,
      results: [{
        type: 'article',
        id: 'elisha_inline_guide',
        title: '✨ ELISHA Inline: Whisper · Name/Chat History · AI · MCQs',
        description: 'Type @user msg (Whisper) | name @user | history @user | ask ... | quiz ...',
        input_message_content: { message_text: guide, parse_mode: 'HTML' },
        reply_markup: { inline_keyboard: [[
          { text: '✍️ Try Whisper', switch_inline_query_current_chat: '@' },
          { text: '🪪 Name History', switch_inline_query_current_chat: 'name @' },
        ]] },
      }, plannerArticle(), inlineSeriesArticle(), ...await inlineMcqArticles('')],
      cache_time: 2,
      is_personal: true,
    }).catch(() => {});
    return;
  }

  const privacy = await inlinePrivacyArticles(q, iq.from, CONFIG.botUsername);
  if (privacy) {
    await api.answerInlineQuery({
      inline_query_id: iq.id, results: privacy.articles, cache_time: privacy.whisper ? 0 : 2, is_personal: true,
    }).catch(() => {});
    return;
  }
  const low = q.toLowerCase();

  if (/^(quiz|mcq)/i.test(q)) {
    await api.answerInlineQuery({
      inline_query_id: iq.id,
      results: await inlineMcqArticles(q.replace(/^(quiz|mcq)\s*/i, '')),
      cache_time: 2,
      is_personal: true,
    }).catch(() => {});
    return;
  }

  const dedicated = /^(?:test|series|name |names |uname |username |sg |sangmata |nh |unh |history |chathistory |chat |ch |whois |info )/i.test(q);
  const prompt = q.replace(/^ask\s+/i, '').trim();
  const cards = await inlineMcqArticles(q);
  if (/(?:test|syllabus|yakeen|planner)/.test(low)) cards.unshift(plannerArticle());
  if (/(?:series|udaan|khamosh|episode|motivation)/.test(low)) cards.unshift(inlineSeriesArticle());
  if (!dedicated && Array.from(prompt).length >= 3) cards.unshift(await inlineAskArticle(prompt));
  await api.answerInlineQuery({
    inline_query_id: iq.id, results: cards, cache_time: 2, is_personal: true,
  }).catch(() => {});
}

async function emptyInline(iq) {
  if (iq.id) await api.answerInlineQuery({ inline_query_id: iq.id, results: [], cache_time: 0, is_personal: true }).catch(() => {});
}

export default protectUpdate('inline_query', handleUpdate, emptyInline);

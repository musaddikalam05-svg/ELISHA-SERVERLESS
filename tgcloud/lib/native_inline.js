import { cache, db } from 'sdk';
import { askElishaAi } from './ai_client.js';
import { escapeHtml, safeSlice } from './config.js';
import { api } from './tg_api.js';

const options = ['A', 'B', 'C', 'D'];
const escapeText = (value) => escapeHtml(value).replaceAll("'", '&#x27;');
const askKey = (id) => 'native-inline-ask:' + id;
const correct = (row) => (row.correct_option || 'A').trim().toUpperCase().slice(0, 1);

function button(text, callback_data) {
  return { text, callback_data };
}

function mcqCard(row, chosen) {
  const { id } = row;
  const lines = [
    '🎯 <b>ELISHA INLINE MCQ</b> · <i>' +
      escapeText(row.subject || 'NEET') + ' (' + escapeText(row.chapter || 'Practice') + ')</i>',
    '━━━━━━━━━━━━━━━━━━',
    '<b>Q:</b> ' + escapeText(row.question_text) + '\n',
    ...options.map((letter) => '<b>(' + letter + ')</b> ' + escapeText(row['option_' + letter.toLowerCase()])),
  ];
  let buttons;
  if (chosen) {
    const answer = correct(row);
    lines.push('', chosen === answer
      ? '✅ <b>Correct! Option (' + answer + ')</b>'
      : '❌ <b>Selected (' + chosen + ') · Correct: (' + answer + ')</b>');
    const explanation = escapeText(safeSlice(row.explanation, 450));
    if (explanation) lines.push('<blockquote expandable>' + explanation + '</blockquote>');
    buttons = [button('🎲 Next Random MCQ', 'nminl:nextmcq:' + id)];
  } else {
    buttons = options.map((letter) => button(letter, 'nminl:mcq:' + id + ':' + letter));
  }
  return { text: lines.join('\n'), reply_markup: { inline_keyboard: [buttons] } };
}

async function searchQuestions(topic, limit) {
  return db.all(
    'SELECT * FROM question_bank WHERE LENGTH(TRIM(question_text)) BETWEEN 20 AND 380' +
    (topic ? ' AND (subject LIKE :topic OR chapter LIKE :topic OR question_text LIKE :topic)' : '') +
    ' ORDER BY RANDOM() LIMIT :limit',
    { ':limit': limit, ...(topic ? { ':topic': '%' + topic + '%' } : {}) },
  ).catch(() => []);
}

function article(id, title, description, card) {
  return {
    type: 'article', id, title, description,
    input_message_content: { message_text: card.text, parse_mode: 'HTML' },
    reply_markup: card.reply_markup,
  };
}

export async function inlineMcqArticles(topic) {
  const questions = await searchQuestions(topic, 6);
  return questions.map((row) => article(
    'mcq_' + row.id,
    '🎯 [' + (row.subject ?? 'NEET') + '] ' + safeSlice(row.question_text, 55),
    'Chapter: ' + (row.chapter ?? 'Practice') + ' · Interactive 4-option MCQ',
    mcqCard(row),
  ));
}

export async function inlineAskArticle(prompt) {
  let id;
  do {
    id = Math.floor(Math.random() * 0x100000000).toString(16).padStart(8, '0');
  } while (!await cache.add(askKey(id), safeSlice(prompt, 500)));
  return article(
    'ask_' + id,
    '⚡ Ask Elisha AI: ' + safeSlice(prompt, 48),
    'Send interactive AI answer card into this chat',
    {
      text: '🧠 <b>Question:</b> ' + escapeText(safeSlice(prompt, 280)) +
        '\n━━━━━━━━━━━━━━━━━━\n⏳ <i>Tap button below to generate instant Elisha AI answer!</i>',
      reply_markup: { inline_keyboard: [[button('⚡ Generate Answer Now', 'nminl:ask:' + id)]] },
    },
  );
}

export async function handleNativeInlineCallback(cq) {
  const [prefix, act, id, option] = String(cq?.data || '').split(':');
  if (prefix !== 'nminl' || !['ask', 'mcq', 'nextmcq'].includes(act)) return false;
  const answer = (text, show_alert = false) =>
    api.answerCallbackQuery({ callback_query_id: cq.id, text, show_alert });
  const edit = ({ text, reply_markup }) => {
    const address = cq.inline_message_id
      ? { inline_message_id: cq.inline_message_id }
      : { chat_id: cq.message?.chat?.id, message_id: cq.message?.message_id };
    return api.editMessageText({ ...address, text, parse_mode: 'HTML', reply_markup }).catch(() => {});
  };

  if (act === 'mcq') {
    const row = await db.get('SELECT * FROM question_bank WHERE id = :id', { ':id': Number(id) }).catch(() => null);
    const chosen = String(option || '').toUpperCase();
    if (!row || !options.includes(chosen)) {
      await answer('Question expired.', true);
      return true;
    }
    const key = correct(row);
    await answer(chosen === key ? '✅ Sahi jawab!' : '❌ Galat! Sahi answer (' + key + ') hai.', true);
    await edit(mcqCard(row, chosen));
    return true;
  }
  if (act === 'nextmcq') {
    const [row] = await searchQuestions('', 1);
    await answer(row ? '🎲 Loaded new MCQ!' : 'No more questions right now.');
    if (row) await edit(mcqCard(row));
    return true;
  }

  const prompt = await cache.get(askKey(id));
  if (!prompt) {
    await answer('Query expired. Type @Elisha_m_bot ask <question> again.', true);
    return true;
  }
  await answer('⚡ Generating answer...');
  let reply;
  try {
    const result = await askElishaAi({
      chatId: cq.from?.id, prompt, mode: 'inline',
      systemPromptOverride: 'You are Elisha. Answer clearly and concisely in natural Roman Hinglish + English (max 600 chars, no Devanagari).',
    });
    reply = safeSlice(result?.text || 'Could not generate right now.', 1200);
  } catch (error) {
    reply = 'Error: ' + error.message;
  }
  await edit({
    text: '🧠 <b>Question:</b> ' + escapeText(safeSlice(prompt, 260)) + '\n━━━━━━━━━━━━━━━━━━\n' +
      escapeText(reply) + '\n\n— <i>Elisha AI</i> ✨',
    reply_markup: { inline_keyboard: [] },
  });
  return true;
}

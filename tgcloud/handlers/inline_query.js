import { getModeBool } from '../lib/native_modes_settings.js';
import { isPowerEnabled } from '../lib/power.js';
import { db, kv } from 'sdk';
import { api } from '../lib/tg_api.js';
import { whispers } from '../schema.js';
import { escapeHtml, nowSec, safeRun } from '../lib/config.js';
import { askElishaAi } from '../lib/ai_client.js';
import { pickRandomQuestion } from '../lib/quiz_engine.js';
import { renderYakeenTestView } from '../lib/yakeen_planner.js';
import { workerResolveEntity } from '../lib/worker_client.js';
import { isSilentlyBlocked } from '../lib/owner_tools.js';

export default async function (iq) {
  if (!await isPowerEnabled()) return;
  if (!await getModeBool('inline_mode')) return;
  if (!iq || !iq.id) return;
  const q = String(iq.query || '').trim();
  const uid = iq.from?.id || 0;
  if (await isSilentlyBlocked(uid)) return;
  const senderName = iq.from?.first_name || 'Someone';

  // Empty query -> show full inline command menu
  if (!q) {
    const yk = renderYakeenTestView(null);
    await api.answerInlineQuery({
      inline_query_id: iq.id,
      results: [
        {
          type: 'article',
          id: 'iq_help_whisper',
          title: '🤫 Secret / Burn / Anon Whisper',
          description: 'Type: @user msg  |  burn @user msg  |  anon @user msg  |  aburn @user msg',
          input_message_content: {
            message_text:
              '🤫 <b>ELISHA INLINE MODE</b>\n' +
              '• <code>@Elisha_m_bot @user secret</code> — Secret Whisper\n' +
              '• <code>@Elisha_m_bot burn @user secret</code> — 1-Time Burn Whisper\n' +
              '• <code>@Elisha_m_bot anon @user secret</code> — Anonymous Whisper\n' +
              '• <code>@Elisha_m_bot quiz Biology</code> — Live 4-Option NEET MCQ\n' +
              '• <code>@Elisha_m_bot ask Lenz law</code> — Instant AI Answer\n' +
              '• <code>@Elisha_m_bot name @user</code> — Live SangMata Lookup\n' +
              '• <code>@Elisha_m_bot test</code> — Upcoming Yakeen 2.0 Test',
            parse_mode: 'HTML',
          },
        },
        {
          type: 'article',
          id: 'iq_upcoming_test',
          title: '📢 Share Upcoming Yakeen 2.0 Test & Syllabus',
          description: 'Send the next NEET 2.0 test schedule card directly into this chat',
          input_message_content: { message_text: yk.text, parse_mode: 'HTML' },
        },
      ],
      cache_time: 10,
    }).catch(() => {});
    return;
  }

  const low = q.toLowerCase();

  // 1. `@Elisha_m_bot test` -> Upcoming Yakeen 2.0 Test Card
  if (low === 'test' || low === 'yakeen' || low === 'rts') {
    const yk = renderYakeenTestView(null);
    await api.answerInlineQuery({
      inline_query_id: iq.id,
      results: [
        {
          type: 'article',
          id: `yk_${Date.now().toString(36)}`,
          title: '📢 Upcoming Yakeen NEET 2.0 Test Card',
          description: 'Tap to share full Physics, Chemistry, Botany & Zoology syllabus',
          input_message_content: { message_text: yk.text, parse_mode: 'HTML' },
        },
      ],
      cache_time: 30,
    }).catch(() => {});
    return;
  }

  // 2. `@Elisha_m_bot quiz [subject/topic]` -> Interactive 4-Option NEET/JEE MCQ
  if (low === 'quiz' || low.startsWith('quiz ')) {
    const topic = q.slice(4).trim();
    const item = await pickRandomQuestion({ subject: topic });
    if (!item) {
      await api.answerInlineQuery({
        inline_query_id: iq.id,
        results: [{ type: 'article', id: 'noq', title: '⚠️ No matching question found', input_message_content: { message_text: 'No question found for that topic.' } }],
        cache_time: 5,
      }).catch(() => {});
      return;
    }
    const qid = item.id;
    const corr = String(item.correct_option || item.correctOption || 'A').toUpperCase();
    const oA = String(item.option_a || item.optionA || 'A');
    const oB = String(item.option_b || item.optionB || 'B');
    const oC = String(item.option_c || item.optionC || 'C');
    const oD = String(item.option_d || item.optionD || 'D');
    const qTxt = String(item.question_text || item.questionText || '');
    const sub = String(item.subject || 'NEET Quiz');
    await kv.set(`iqquiz:${qid}`, { corr, exp: String(item.explanation || '').slice(0, 140) }, { ttl: 86400 }).catch(() => {});

    const card =
      `🧠 <b>[${escapeHtml(sub)}] LIVE INLINE MCQ</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `<b>Q:</b> ${escapeHtml(qTxt)}\n\n` +
      `<b>A)</b> ${escapeHtml(oA)}\n` +
      `<b>B)</b> ${escapeHtml(oB)}\n` +
      `<b>C)</b> ${escapeHtml(oC)}\n` +
      `<b>D)</b> ${escapeHtml(oD)}\n\n` +
      '👇 <i>Tap your answer below:</i>';

    await api.answerInlineQuery({
      inline_query_id: iq.id,
      results: [
        {
          type: 'article',
          id: `quiz_${qid}_${Date.now().toString(36)}`,
          title: `🧠 ${sub}: ${qTxt.slice(0, 65)}`,
          description: `A) ${oA.slice(0, 28)} · B) ${oB.slice(0, 28)}`,
          input_message_content: { message_text: card, parse_mode: 'HTML' },
          reply_markup: {
            inline_keyboard: [
              [
                { text: '🅰️ Option A', callback_data: `iqquiz:${qid}:A` },
                { text: '🅱️ Option B', callback_data: `iqquiz:${qid}:B` },
              ],
              [
                { text: '🅲 Option C', callback_data: `iqquiz:${qid}:C` },
                { text: '🅳 Option D', callback_data: `iqquiz:${qid}:D` },
              ],
            ],
          },
        },
      ],
      cache_time: 0,
    }).catch(() => {});
    return;
  }

  // 3. `@Elisha_m_bot ask <question>` -> Instant Elisha AI Answer Card
  if (low.startsWith('ask ') && q.length > 6) {
    const prompt = q.slice(4).trim();
    const res = await askElishaAi({ chatId: uid, userName: senderName, prompt, mode: 'doubt' });
    const ans = res?.text || 'AI temporarily busy — try again in a moment.';
    await api.answerInlineQuery({
      inline_query_id: iq.id,
      results: [
        {
          type: 'article',
          id: `ask_${Date.now().toString(36)}`,
          title: `✨ Elisha AI: ${prompt.slice(0, 60)}`,
          description: ans.slice(0, 90),
          input_message_content: {
            message_text:
              `❓ <b>Question:</b> ${escapeHtml(prompt)}\n━━━━━━━━━━━━━━━━━━\n${escapeHtml(ans.slice(0, 3500))}\n\n<i>— ✨ ELISHA AI (${escapeHtml(res?.provider || 'Serverless')})</i>`,
            parse_mode: 'HTML',
          },
        },
      ],
      cache_time: 5,
    }).catch(() => {});
    return;
  }

  // 4. `@Elisha_m_bot name <@user|id>` -> Live SangMata Entity Lookup via Railway Telethon
  if (low.startsWith('name ') && q.length > 6) {
    const ref = q.slice(5).trim().replace(/^@/, '');
    const res = await workerResolveEntity(ref, true);
    const card = res?.ok
      ? `🔎 <b>SANGMATA ENTITY INTEL</b>\n━━━━━━━━━━━━━━━━━━\n• <b>Name:</b> ${escapeHtml(res.full_name || res.first_name || 'Unknown')}\n• <b>Username:</b> ${res.username ? '@' + escapeHtml(res.username) : 'None'}\n• <b>ID:</b> <code>${res.id}</code>\n• <b>Bio:</b> ${escapeHtml(res.bio || 'Empty')}`
      : `⚠️ Could not resolve <code>${escapeHtml(ref)}</code> (${escapeHtml(res?.error || 'offline')}).`;
    await api.answerInlineQuery({
      inline_query_id: iq.id,
      results: [
        {
          type: 'article',
          id: `name_${Date.now().toString(36)}`,
          title: res?.ok ? `🔎 ${res.full_name || ref} (${res.id})` : `⚠️ Lookup failed for ${ref}`,
          description: res?.ok ? `Bio: ${(res.bio || 'Empty').slice(0, 70)}` : 'Tap to send notice',
          input_message_content: { message_text: card, parse_mode: 'HTML' },
        },
      ],
      cache_time: 10,
    }).catch(() => {});
    return;
  }

  // 5. Whisper modes: `@user msg` | `burn @user msg` | `anon @user msg` | `aburn @user msg`
  const parts = q.split(/\s+/);
  let mode = 'normal';
  let startIdx = 0;
  if (['burn', 'anon', 'aburn'].includes(parts[0].toLowerCase()) && parts.length >= 3) {
    mode = parts[0].toLowerCase();
    startIdx = 1;
  }

  if (parts.length - startIdx < 2) {
    await api.answerInlineQuery({
      inline_query_id: iq.id,
      results: [
        {
          type: 'article',
          id: 'whisp_tip',
          title: '🔒 Send a Secret / Burn / Anon Whisper',
          description: 'Format: @username message  |  burn @user message  |  anon @user message',
          input_message_content: { message_text: '🔒 Use inline: <code>@Elisha_m_bot @username your secret message</code>', parse_mode: 'HTML' },
        },
      ],
      cache_time: 5,
    }).catch(() => {});
    return;
  }

  const targetRef = parts[startIdx];
  const rawSecret = parts.slice(startIdx + 1).join(' ').slice(0, 180);
  const wid = `${mode[0]}_${uid.toString(36)}_${Date.now().toString(36)}`;
  const encodedSecret = mode === 'burn' || mode === 'aburn' ? `🔥[BURN] ${rawSecret}` : rawSecret;

  await safeRun(db.insert(whispers).values({ id: wid, senderId: uid, targetRef, secretText: encodedSecret, createdAt: nowSec() }));

  const isBurn = mode === 'burn' || mode === 'aburn';
  const isAnon = mode === 'anon' || mode === 'aburn';
  const titleBadge = isBurn && isAnon ? '🔥🕵️ Anonymous Burn Whisper' : isBurn ? '🔥 1-Time Burn Whisper' : isAnon ? '🕵️ Anonymous Whisper' : '🔒 Secret Whisper';
  const fromLine = isAnon ? '<i>From: Anonymous 🕵️</i>' : `<i>From: ${escapeHtml(senderName)}</i>`;
  const burnLine = isBurn ? '\n<i>🔥 Self-destructs immediately after target reads it once!</i>' : '';

  await api.answerInlineQuery({
    inline_query_id: iq.id,
    results: [
      {
        type: 'article',
        id: wid,
        title: `${titleBadge} → ${targetRef}`,
        description: rawSecret.slice(0, 65),
        input_message_content: {
          message_text: `${titleBadge} for <b>${escapeHtml(targetRef)}</b>\n${fromLine}${burnLine}\nOnly they can open it.`,
          parse_mode: 'HTML',
        },
        reply_markup: {
          inline_keyboard: [[{ text: isBurn ? '🔥 Read Once (Burn)' : '👀 Open Whisper', callback_data: `whisp:${wid}` }]],
        },
      },
    ],
    cache_time: 0,
  }).catch(() => {});
}

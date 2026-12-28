import { getModeBool } from '../lib/native_modes_settings.js';
import { isPowerEnabled } from '../lib/power.js';
import { db } from 'sdk';
import { api } from '../lib/tg_api.js';
import { whispers } from '../schema.js';
import { CONFIG, escapeHtml, nowSec, safeRun } from '../lib/config.js';
import { inlineAskArticle, inlineMcqArticles } from '../lib/native_inline.js';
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

  if (!q) {
    const planner = renderYakeenTestView(null);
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
      }, {
        type: 'article',
        id: 'yakeen_next',
        title: '📅 Upcoming Yakeen 2.0 Test & Syllabus',
        input_message_content: { message_text: planner.text, parse_mode: 'HTML' },
      }, ...await inlineMcqArticles('')],
      cache_time: 2,
      is_personal: true,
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

  if (/^(quiz|mcq)/i.test(q)) {
    await api.answerInlineQuery({
      inline_query_id: iq.id,
      results: await inlineMcqArticles(q.replace(/^(quiz|mcq)\s*/i, '')),
      cache_time: 2,
      is_personal: true,
    }).catch(() => {});
    return;
  }

  const isWhisper = /^(?:(?:whisper|wh|burn|anon|aburn)\s+@?\w+|@\w+)(?:\s|$)/i.test(q);
  const dedicated = /^(?:test|series|name |names |uname |username |sg |sangmata |nh |unh |history |chathistory |chat |ch |whois |info )/i.test(q);
  if (!isWhisper && !dedicated && Array.from(q).length >= 3) {
    const prompt = q.replace(/^ask\s+/i, '').trim();
    const cards = await inlineMcqArticles(q);
    if ([...prompt].length >= 3) cards.unshift(await inlineAskArticle(prompt));
    await api.answerInlineQuery({
      inline_query_id: iq.id, results: cards, cache_time: 2, is_personal: true,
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

  if (!isWhisper) {
    await api.answerInlineQuery({
      inline_query_id: iq.id, results: await inlineMcqArticles(q), cache_time: 2, is_personal: true,
    }).catch(() => {});
    return;
  }

  // 5. Whisper modes: `@user msg` | `burn @user msg` | `anon @user msg` | `aburn @user msg`
  const parts = q.split(/\s+/);
  let mode = 'normal';
  let startIdx = ['whisper', 'wh'].includes(parts[0].toLowerCase()) ? 1 : 0;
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
    is_personal: true,
  }).catch(() => {});
}

import { db } from 'sdk';
import { api } from './tg_api.js';
const escape = value => String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#x27;');
const answered = async (pollId,userId) => Boolean(await db.get('SELECT 1 FROM drip_poll_answers WHERE poll_id=:poll AND user_id=:uid LIMIT 1', { ':poll':pollId, ':uid':userId }));
// Phase 11 owns uncached AI generation; this seam serves only source-marked generated explanations.
export async function sendDripExplanationDm(userId,pollId) {
  if (!await answered(pollId,userId)) return false;
  const row = await db.get('SELECT * FROM drip_poll_tracking WHERE poll_id=:poll', { ':poll':pollId });
  const cached = String(row?.explanation || '').trim();
  if (!row || !cached.startsWith('[DRIP_AI_V8]') || Array.from(cached).length <= 40) return false;
  let message = `💡 <b>Drip Practice — Detailed Explanation</b>\n\n<b>Question:</b> ${escape(row.question_text || '')}\n<b>Correct option:</b> ${escape(row.correct_option || '')}\n\n${escape(cached.slice('[DRIP_AI_V8]'.length).trim() || 'Explanation is not available yet.')}`;
  const chunks = [];
  while (Array.from(message).length > 3900) {
    const points = Array.from(message);let cut = points.slice(0,3900).lastIndexOf('\n');
    if (cut < 1000) cut = 3900;
    chunks.push(points.slice(0,cut).join(''));message = points.slice(cut).join('').trimStart();
  }
  chunks.push(message);
  for (const text of chunks) await api.sendMessage({ chat_id:userId,text,parse_mode:'HTML',disable_web_page_preview:true });
  return true;
}
export async function deliverDripStartDeepLink(msg,payload) {
  if (!String(payload).startsWith('dripexp_')) return false;
  if (!msg.from || msg.chat?.type !== 'private') return true;
  const pollId = payload.slice(8), uid = msg.from.id;
  if (!await answered(pollId,uid)) {
    await api.sendMessage({ chat_id:msg.chat.id,text:'You need to answer that exact Drip Practice poll with this Telegram account before viewing its explanation.' });return true;
  }
  try {
    const sent = await sendDripExplanationDm(uid,pollId);
    await api.sendMessage({ chat_id:msg.chat.id,text:sent?'✅ Your Drip Practice explanation has been sent above.':"⚠️ I couldn't generate the detailed explanation right now. Please try again later." });
  } catch (error) {
    console.error('Drip deep-link explanation delivery failed',pollId,uid,String(error?.message || error));
    await api.sendMessage({ chat_id:msg.chat.id,text:"❌ I couldn't send the explanation right now. Please try the Explanation button again." });
  }
  return true;
}

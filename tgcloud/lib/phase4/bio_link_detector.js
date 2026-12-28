import { api, cache, db, tasks } from 'sdk';
import { escapeHtml, getGroupSetting, isChatAdmin, isOwner, nowSec } from '../config.js';
import { sendCatalogMessage } from '../group_ui.js';
import { extractSettingsHtml } from '../settings_customizer.js';
import { workerResolveEntity } from '../worker_client.js';
import { ownerActionNotice } from './ban_words.js';
import { checkLinks } from './link_type_rules.js';
import { absent, member, moderate, protectedMember, recentlyBanned } from './moderation_shield.js';
import { actionKeyboard, answer, edit, fullName, groupMessage, markup, mention, send } from './shared.js';

const serviceFields = [
  'new_chat_members', 'left_chat_member', 'new_chat_title', 'new_chat_photo', 'delete_chat_photo',
  'group_chat_created', 'supergroup_chat_created', 'migrate_to_chat_id', 'migrate_from_chat_id', 'pinned_message',
  'forum_topic_created', 'forum_topic_closed', 'forum_topic_reopened', 'forum_topic_edited',
  'general_forum_topic_hidden', 'general_forum_topic_unhidden', 'video_chat_started',
  'video_chat_ended', 'video_chat_scheduled', 'video_chat_participants_invited', 'message_auto_delete_timer_changed',
];
const pair = (cid, uid) => ({ ':c': cid, ':u': uid });
const threadOf = msg => msg.is_topic_message ? msg.message_thread_id : undefined;
const stateFor = (cid, uid) => db.get('SELECT * FROM phase4_bio_state WHERE chat_id=:c AND user_id=:u', pair(cid, uid));
const routeFor = async cid => Number(await getGroupSetting(cid, 'bio_link_alert_chat_id', '0')) || null;

async function writeState(cid, uid, { muted, alert, dismiss }) {
  return db.run(`INSERT INTO phase4_bio_state (chat_id,user_id,muted,alert_until,dismiss_until)
    VALUES (:c,:u,COALESCE(:m,0),COALESCE(:a,0),COALESCE(:d,0)) ON CONFLICT(chat_id,user_id) DO UPDATE SET
    muted=COALESCE(:m,muted),alert_until=COALESCE(:a,alert_until),dismiss_until=COALESCE(:d,dismiss_until)`,
  { ...pair(cid, uid), ':m': muted ?? null, ':a': alert ?? null, ':d': dismiss ?? null });
}

async function remember(cid, uid, chat, sent, thread) {
  if (!sent?.message_id) return;
  await db.run('INSERT OR REPLACE INTO phase4_bio_alerts (chat_id,user_id,alert_chat_id,message_id,thread_id) VALUES (:c,:u,:a,:m,:t)',
    { ...pair(cid, uid), ':a': chat, ':m': sent.message_id, ':t': thread ?? null });
  await db.run(`DELETE FROM phase4_bio_alerts WHERE chat_id=:c AND user_id=:u AND rowid IN (
    SELECT rowid FROM phase4_bio_alerts WHERE chat_id=:c AND user_id=:u ORDER BY rowid DESC LIMIT -1 OFFSET 16)`, pair(cid, uid));
}

async function clearButtons(cid, uid, cq) {
  const records = await db.all('SELECT alert_chat_id,message_id FROM phase4_bio_alerts WHERE chat_id=:c AND user_id=:u', pair(cid, uid));
  for (const row of records) {
    if (row.alert_chat_id !== cq.message.chat.id || row.message_id !== cq.message.message_id) {
      await sendCatalogMessage(api, 'group_9e3d23e0c39b3bec', { id: row.alert_chat_id, type: 'supergroup' }, 'editMessageReplyMarkup', { chat_id: row.alert_chat_id, message_id: row.message_id, reply_markup: markup([]) }).catch(() => {});
    }
  }
  await db.run('DELETE FROM phase4_bio_alerts WHERE chat_id=:c AND user_id=:u', pair(cid, uid));
}

async function profileBio(user, force) {
  const key = 'phase4:bio:' + user.id;
  const cached = force ? null : await cache.get(key).catch(() => null);
  if (cached !== null) return cached.bio;
  let response = await workerResolveEntity(user.username || user.id, true);
  if (!response?.ok && user.username) response = await workerResolveEntity(user.id, true);
  if (!response?.ok) {
    const chat = await api.getChat({ chat_id: user.id }).catch(() => null);
    if (!chat || typeof chat.bio !== 'string') return null;
    response = chat;
  }
  const bio = response.bio || '';
  await cache.set(key, { bio }, { ttl: 300 }).catch(() => {});
  return bio;
}

export async function handleBioMessage(msg) {
  if (!groupMessage(msg) || !msg.from || msg.from.is_bot || msg.sender_chat || serviceFields.some(key => msg[key])) return;
  const cid = msg.chat.id, uid = msg.from.id;
  const enabled = await db.get('SELECT enabled FROM bio_link_group_settings WHERE chat_id=:c', { ':c': cid });
  if (!enabled?.enabled || await isOwner(uid) || await recentlyBanned(cid, uid)) return;
  const current = await member(cid, uid);
  if (!current || absent(current.status) || ['creator', 'administrator'].includes(current.status)) return;
  const lock = `phase4:bio-check:${cid}:${uid}`;
  if (!await cache.add(lock, 1, { ttl: 30 }).catch(() => false)) return;
  try {
    const now = nowSec();
    const state = await stateFor(cid, uid);
    if (state?.dismiss_until > now || (state?.alert_until > now && !state.muted)) return;
    const bio = await profileBio(msg.from, Boolean(state?.muted));
    if (bio === null) return;
    const blocked = await checkLinks(msg.chat, bio, [], 'bio');
    const profile = mention(uid, msg.from.first_name || 'Unknown');
    const thread = threadOf(msg);
    if (!blocked) {
      if (!state) return;
      if (state.muted && current.status === 'restricted' && await moderate(cid, uid, 'unmute', { snapshot: current }).catch(() => false)) {
        await send(msg, `🔊 <b>Automatically Unmuted</b>\n\n👤 <b>Member:</b> ${profile}\n🆔 <b>User ID:</b> <code>${uid}</code>\n✅ <b>Reason:</b> Link removed from profile bio. Messaging permission has been restored.`, { thread }).catch(() => {});
      }
      await writeState(cid, uid, { muted: 0, alert: 0, dismiss: 0 });
      return;
    }
    if (state?.alert_until > now) return;
    const already = Boolean(state?.muted);
    if (already && current.status === 'restricted' && current.can_send_messages === false) return;
    let muted = false;
    let error;
    try {
      muted = await moderate(cid, uid, 'mute', { snapshot: current });
      if (!muted) throw new Error('Restriction failed');
    } catch (err) { error = err; }
    await writeState(cid, uid, { muted: Number(muted), alert: now + 180 });
    if (already) return;
    const label = escapeHtml(blocked.label);
    const result = muted
      ? `🔇 <b>Automatic Mute:</b> Muted indefinitely until the link is removed from bio.\n🔗 <b>Detected Type:</b> ${label}\n📌 <b>Reason:</b> A ${label} was found in your profile bio.`
      : `⚠️ <b>Automatic Mute Failed:</b> ${escapeHtml(error?.name || 'Error')}. Please check bot permissions.`;
    const keyboard = actionKeyboard(cid, uid, 'bio');
    const sent = await send(msg, `⚠️ <b>Bio Link Detected</b>\n\n👤 <b>Member:</b> ${profile}\n🆔 <b>User ID:</b> <code>${uid}</code>\n${result}\n\n📌 <b>Reason:</b> Your profile bio contains a ${label}. Please remove the link from your bio to restore messaging access.`, { thread, reply_markup: keyboard }).catch(() => null);
    await remember(cid, uid, cid, sent, thread);
    const destination = await routeFor(cid);
    if (destination && destination !== cid) {
      const title = escapeHtml(msg.chat.title || 'Unknown Group');
      const remote = await send({ chat: { id: destination } }, `⚠️ <b>BIO LINK DETECTED</b>\n\n👥 <b>Source Group:</b> ${title}\n👤 <b>Member:</b> ${profile}\n🆔 <b>User ID:</b> <code>${uid}</code>\n\n${result}\n🔗 <b>Detected Type:</b> ${label}\n⏱️ <b>Mute Duration:</b> Until bio link is removed\nReason: A ${label} was found in the member's profile bio.`,
        { reply_markup: keyboard }).catch(() => null);
      await remember(cid, uid, destination, remote, thread);
    }
  } finally {
    await cache.delete(lock).catch(() => {});
  }
}

export async function handleBioCallback(cq) {
  const [prefix, action, rawChat, rawUser] = String(cq.data).split(':');
  if (prefix !== 'bio') return false;
  if (!cq.message) return true;
  const cid = Number(rawChat), uid = Number(rawUser), clicked = cq.message.chat.id;
  if (!cid || !uid || !['mute', 'unmute', 'ban', 'kick', 'dismiss'].includes(action)) await answer(cq, 'Invalid action.', true);
  else if (clicked !== cid && clicked !== await routeFor(cid)) await answer(cq, 'Invalid alert.', true);
  else if (!await isChatAdmin(cid, cq.from.id)) await answer(cq, '🚫 Only group admins can use this.', true);
  else if (action === 'dismiss') {
    await writeState(cid, uid, { muted: 0, alert: 0, dismiss: nowSec() + 86400 });
    await answer(cq, '✅ Alerts for this member are paused for 24 hours.');
    await tasks.enqueue('delete_msg', { chatId: clicked, messageId: cq.message.message_id }, { delay: 2 })
      .catch(() => api.deleteMessage({ chat_id: clicked, message_id: cq.message.message_id }).catch(() => {}));
  } else {
    const target = await member(cid, uid);
    if (await protectedMember(cid, uid, target)) {
      await answer(cq, await isOwner(uid) ? '🛡️ This user is protected.' : '🛡️ Administrators and the group owner are protected.', true);
      return true;
    }
    if (absent(target?.status)) {
      await answer(cq, 'This member is no longer in the group.', true);
      await api.editMessageReplyMarkup({ chat_id: clicked, message_id: cq.message.message_id, reply_markup: markup([]) }).catch(() => {});
      return true;
    }
    try {
      const stored = clicked === cid ? null : await db.get(`SELECT thread_id FROM phase4_bio_alerts WHERE chat_id=:c AND user_id=:u AND has_thread_info=1
        ORDER BY (alert_chat_id=:a AND message_id=:m) DESC,rowid DESC LIMIT 1`,
        { ...pair(cid, uid), ':a': clicked, ':m': cq.message.message_id });
      const thread = clicked === cid ? threadOf(cq.message) : stored?.thread_id ?? undefined;
      if (!await moderate(cid, uid, action, { snapshot: target })) {
        await answer(cq, action === 'unmute' ? '⚠️ Could not unmute this member (may already be banned/left).' : "Action failed. Check the bot's admin permissions.", true);
        return true;
      }
      await writeState(cid, uid, { muted: Number(action === 'mute'), alert: 0, dismiss: action === 'unmute' ? nowSec() + 86400 : 0 });
      if (action === 'unmute') {
        const personal = await db.get('SELECT muted_by FROM group_personal_mutes WHERE chat_id=:c AND user_id=:u', pair(cid, uid));
        if (personal && (!await isOwner(personal.muted_by) || await isOwner(cq.from.id))) {
          await db.run('DELETE FROM group_personal_mutes WHERE chat_id=:c AND user_id=:u', pair(cid, uid));
        }
      }
      const result = {
        mute: '🔇 Member muted until the link is removed from their bio.',
        unmute: '🔊 Member unmuted & 24h bio-link grace cooldown applied.',
        kick: '👢 Member kicked from the group.', ban: '🔨 Member banned.',
      }[action];
      await answer(cq, result, true);
      const originalHtml = cq.message.entities?.length ? extractSettingsHtml(cq.message) : escapeHtml(cq.message.text || '');
      await edit(cq, `${originalHtml}\n\n<b>Action Result:</b> ${escapeHtml(result)}`, markup([]), true, 'group_4e06230851d9c902',
        { original_html: originalHtml, 'escape(result)': escapeHtml(result) }).catch(() => {});
      await clearButtons(cid, uid, cq);
      if (action !== 'mute') {
        const name = target?.user ? fullName(target.user) : 'Member';
        const [emoji, past] = { unmute: ['🔊', 'unmuted'], ban: ['🚫', 'banned'], kick: ['👢', 'kicked'] }[action];
        const source = clicked === cid ? cq.message.chat : await api.getChat({ chat_id: cid }).catch(() => null);
        if (clicked === cid || stored || !source?.is_forum) {
          await send({ chat: source || { id: cid } }, `${emoji} ${mention(uid, name)} was ${past} by an admin.`, { thread, key: 'group_894f677567db16fd' }).catch(() => {});
        }
        await ownerActionNotice(cid, source?.title, `${action === 'unmute' ? '🔓' : emoji} ${past[0].toUpperCase() + past.slice(1)} by an admin`, uid, name, cq.from.id, 'Bio Link Detector alert', thread);
      }
    } catch {
      await answer(cq, "Action failed. Check the bot's admin permissions.", true);
    }
  }
  return true;
}

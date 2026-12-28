import { protectUpdate } from '../lib/runtime_ready.js';
import { isPowerEnabled } from '../lib/power.js';
import { db } from 'sdk';
import { api } from '../lib/tg_api.js';
import { eq } from 'sdk/db';
import { groups } from '../schema.js';
import { escapeHtml, getEnv, isOwner, notifyOwnerDm, nowSec, PRIMARY_OWNER_ID, safeRun } from '../lib/config.js';

async function alertOwner(mcm, event, details = []) {
  const { chat, from, old_chat_member: before, new_chat_member: after } = mcm;
  const name = [from?.first_name, from?.last_name].filter(Boolean).join(' ') || 'Unknown';
  const actor = from?.id ? `<a href="tg://user?id=${from.id}">${escapeHtml(name)}</a> (<code>${from.id}</code>)` : 'Unknown';
  await api.sendMessage({
    chat_id: PRIMARY_OWNER_ID,
    parse_mode: 'HTML',
    text: [
      `🔔 <b>ELISHA · ${event}</b>`,
      `📌 Group: ${escapeHtml(chat.title || 'Group')} (<code>${chat.id}</code>)`,
      `👤 By: ${actor}`,
      `Status: ${escapeHtml(before?.status)} → ${escapeHtml(after.status)}`,
      ...details,
    ].join('\n'),
  }).catch(() => {});
}

async function handleUpdate (mcm) {
  if (!await isPowerEnabled()) return;
  if (!mcm?.chat || !mcm.new_chat_member?.status) return;
  const c = mcm.chat;
  if (c.type !== 'group' && c.type !== 'supergroup') return;

  const status = mcm.new_chat_member.status;
  const oldStatus = mcm.old_chat_member?.status || '';
  const actor = mcm.from;
  const isNowIn = status === 'member' || status === 'administrator' || status === 'creator';
  const wasIn = oldStatus === 'member' || oldStatus === 'administrator' || oldStatus === 'creator' ||
    (oldStatus === 'restricted' && mcm.old_chat_member.is_member);
  const isAdmin = status === 'administrator' || status === 'creator';

  if (wasIn && (status === 'left' || status === 'kicked')) {
    // leaveChat also emits my_chat_member. Only report external removals.
    const botId = mcm.new_chat_member.user?.id || mcm.old_chat_member?.user?.id;
    if (!botId || actor?.id !== botId) {
      await alertOwner(mcm, status === 'kicked' ? 'KICKED FROM GROUP' : 'REMOVED FROM GROUP');
    }
    await safeRun(db.update(groups).set({ isBotAdmin: false, updatedAt: nowSec() }).where(eq(groups.id, c.id)));
    return;
  }
  const wasAdmin = oldStatus === 'administrator' || oldStatus === 'creator';
  if (wasIn && (wasAdmin || isAdmin)) {
    const before = wasAdmin ? mcm.old_chat_member : {};
    const after = isAdmin ? mcm.new_chat_member : {};
    const changes = [];
    for (const key of Object.keys({ ...before, ...after }).sort()) {
      if (key !== 'is_anonymous' && (!key.startsWith('can_') || key === 'can_be_edited')) continue;
      if (Boolean(before[key]) === Boolean(after[key])) continue;
      const label = key === 'is_anonymous' ? 'remain anonymous' : key.slice(4).replaceAll('_', ' ');
      changes.push(`${after[key] ? '✅ Granted' : '❌ Revoked'}: ${escapeHtml(label)}`);
    }
    if (wasAdmin !== isAdmin || changes.length) {
      const event = !wasAdmin ? 'PROMOTED TO ADMIN' : !isAdmin ? 'ADMIN RIGHTS REMOVED' : 'ADMIN PERMISSIONS CHANGED';
      await alertOwner(mcm, event, changes);
    }
  }
  if (!isNowIn) return;

  const existing = await db.select().from(groups).where(eq(groups.id, c.id)).get().catch(() => null);
  const autoLeaveOn = (await getEnv('AUTO_LEAVE_UNAPPROVED', '0')) === '1';
  const addedByOwner = actor?.id ? await isOwner(actor.id) : false;

  // Enforce /autoleave on for brand-new unapproved groups added by non-owners
  if (autoLeaveOn && !addedByOwner && (!existing || existing.isApproved === false)) {
    await api.sendMessage({
      chat_id: c.id,
      text: '🔒 <b>Unapproved Group</b>\nELISHA is configured to operate only in Owner-approved groups. Leaving cleanly.',
      parse_mode: 'HTML',
    }).catch(() => {});
    await api.leaveChat({ chat_id: c.id }).catch(() => {});
    await notifyOwnerDm(
      `🚪 <b>AUTO-LEFT UNAPPROVED GROUP</b>\n• <b>Group:</b> ${escapeHtml(c.title || String(c.id))} (<code>${c.id}</code>)\n• <b>Added By:</b> ${escapeHtml(actor?.first_name || 'Unknown')} (<code>${actor?.id || 0}</code>)`
    );
    return;
  }

  await safeRun(
    db
      .insert(groups)
      .values({
        id: c.id,
        title: c.title || `Group ${c.id}`,
        chatType: c.type,
        isBotAdmin: isAdmin,
        isApproved: existing ? existing.isApproved : true,
        updatedAt: nowSec(),
      })
      .onConflictDoUpdate({
        target: groups.id,
        set: { title: c.title || `Group ${c.id}`, isBotAdmin: isAdmin, updatedAt: nowSec() },
      })
  );

  if (!wasIn) {
    const adderTag = actor?.id ? `<a href="tg://user?id=${actor.id}">${escapeHtml(actor.first_name || 'Group Admin')}</a>` : 'Group Admin';
    await api.sendMessage({
      chat_id: c.id,
      text:
        `✨ <b>ELISHA IS LIVE IN ${escapeHtml(c.title || 'THIS GROUP')}!</b>\n` +
        '━━━━━━━━━━━━━━━━━━\n' +
        `Thank you ${adderTag} for adding me! 🎓\n` +
        '• <b>19,382+ NEET/JEE Quiz Bank</b> (<code>/quiz</code>, <code>/alldayquiz</code>)\n' +
        '• <b>Smart Moderation &amp; Anti-Spam</b> (<code>/settings</code>)\n' +
        '• <b>Yakeen 2.0 Test Planner &amp; Study Tracker</b> (<code>/yakeen</code>, <code>/tracker</code>)\n\n' +
        '<i>Tip: Make me Admin with Delete &amp; Restrict rights to unlock full shields.</i>',
      parse_mode: 'HTML',
      reply_markup: { inline_keyboard: [[{ text: '🎓 Open ✨ELISHA ACADEMY', url: 'https://t.me/Elisha_m_bot?start=academy' }]] },
    }).catch(() => {});
  }

  if (!wasIn && !addedByOwner) {
    await notifyOwnerDm(
      `🏘️ <b>ELISHA ADDED TO GROUP</b>\n• <b>Group:</b> ${escapeHtml(c.title || String(c.id))} (<code>${c.id}</code>)\n• <b>Admin:</b> ${isAdmin ? '✅ Yes' : '⚪ Member'}\n• <b>By:</b> ${escapeHtml(actor?.first_name || 'User')} (<code>${actor?.id || 0}</code>)\n\nExit anytime: <code>/leavegroup ${c.id}</code>`
    );
  }
}

export default protectUpdate('my_chat_member', handleUpdate);

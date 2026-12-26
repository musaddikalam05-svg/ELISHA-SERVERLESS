import { db } from 'sdk';
import { api } from '../lib/tg_api.js';
import { eq } from 'sdk/db';
import { groups } from '../schema.js';
import { escapeHtml, getEnv, isOwner, notifyOwnerDm, nowSec, safeRun } from '../lib/config.js';

export default async function (mcm) {
  if (!mcm || !mcm.chat) return;
  const c = mcm.chat;
  if (c.type !== 'group' && c.type !== 'supergroup') return;

  const status = mcm.new_chat_member?.status || '';
  const oldStatus = mcm.old_chat_member?.status || '';
  const actor = mcm.from;
  const isNowIn = status === 'member' || status === 'administrator' || status === 'creator';
  const wasIn = oldStatus === 'member' || oldStatus === 'administrator' || oldStatus === 'creator';
  const isAdmin = status === 'administrator' || status === 'creator';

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

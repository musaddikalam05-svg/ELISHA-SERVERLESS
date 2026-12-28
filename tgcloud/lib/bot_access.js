import { sendCatalogMessage } from './group_ui.js';
import { api } from './tg_api.js';
import { isOwner } from './config.js';
import { GroupRepository, QuizManagerAccessRepository } from './core_repositories.js';

const groups = new GroupRepository();
const access = new QuizManagerAccessRepository();
const backToAdmins = id => ({ inline_keyboard: [[{ text: '🔙 Back to Admins', callback_data: `ba_group:${id}` }]] });

async function currentGroupsKeyboard() {
  const me = await api.getMe();
  const rows = [];
  for (const group of await groups.list_approved()) {
    try {
      const member = await api.getChatMember({ chat_id: group.id, user_id: me.id });
      if (!['member', 'administrator', 'creator'].includes(member.status)) continue;
    } catch { continue; }
    rows.push([{ text: `${group.is_bot_admin ? '🤖' : '⚠️'} ${group.title || group.id}`, callback_data: `ba_group:${group.id}` }]);
  }
  return { inline_keyboard: rows };
}

export async function botAccessCommand(msg) {
  if (!msg?.from || !msg.chat || !(await isOwner(msg.from.id))) return;
  if (msg.chat.type !== 'private') {
    await sendCatalogMessage(api, "group_67a712408b50d8e3", msg.chat, "sendMessage", { chat_id: msg.chat.id, text: "📩 Please use /botaccess in the bot's private chat." });
    return;
  }
  const reply_markup = await currentGroupsKeyboard();
  await api.sendMessage({
    chat_id: msg.chat.id,
    text: reply_markup.inline_keyboard.length
      ? "🔐 Quiz Manager Access\n\nStep 1: Select a group.\nThen I will show that group's current Telegram admins."
      : '🙂‍↔️ No approved groups found.',
    ...(reply_markup.inline_keyboard.length ? { reply_markup } : {}),
  });
}

export async function botAccessCallback(cq) {
  const data = String(cq?.data || '');
  if (!/^(?:ba_group:|ba_admin:|ba_toggle:|ba_back_groups$)/.test(data)) return false;
  if (!(await isOwner(cq.from?.id))) return true;
  await api.answerCallbackQuery({ callback_query_id: cq.id });
  const edit = params => api.editMessageText({ chat_id: cq.message.chat.id, message_id: cq.message.message_id, ...params });
  const [action, groupText, userText] = data.split(':');
  const groupId = Number(groupText), userId = Number(userText);
  if (action === 'ba_group') {
    let admins;
    try { admins = await api.getChatAdministrators({ chat_id: groupId }); }
    catch (err) { await edit({ text: `🙂‍↔️ Could not fetch group admins.\n\n${err?.message || err}` }); return true; }
    if (!admins?.length) { await edit({ text: '🙂‍↔️ No Telegram admins found in this group.' }); return true; }
    const enabled = new Map((await access.list_for_group(groupId)).map(row => [row.user_id, Boolean(row.enabled)]));
    const rows = admins.map(({ user }) => [{
      text: `${enabled.get(user.id) ? '✅' : '🙂‍↔️'} ${[user.first_name, user.last_name].filter(Boolean).join(' ') || 'Unknown'} (${user.username ? '@' + user.username : 'No username'})`,
      callback_data: `ba_admin:${groupId}:${user.id}`,
    }]);
    rows.push([{ text: '🔙 Back to Groups', callback_data: 'ba_back_groups' }]);
    await edit({ text: '👥 Select a Telegram group admin:\n\n✅ = Quiz access ON\n🙂‍↔️ = Quiz access OFF\n\nNew admins do not get access automatically.', reply_markup: { inline_keyboard: rows } });
  } else if (action === 'ba_back_groups') {
    await edit({ text: '🔐 Select a group:', reply_markup: await currentGroupsKeyboard() });
  } else if (action === 'ba_admin') {
    const enabled = await access.is_enabled(userId, groupId);
    await edit({
      text: `👤 User ID: \`${userId}\`\n\nCurrent quiz access: **${enabled ? 'ON' : 'OFF'}**`,
      parse_mode: 'Markdown',
      reply_markup: { inline_keyboard: [[{ text: enabled ? '🔴 Turn OFF access' : '🟢 Turn ON access', callback_data: `ba_toggle:${groupId}:${userId}` }], ...backToAdmins(groupId).inline_keyboard] },
    });
  } else if (action === 'ba_toggle') {
    const enabled = !(await access.is_enabled(userId, groupId));
    await access.set_access(userId, groupId, enabled);
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: '✅ Access updated.', show_alert: false });
    await edit({ text: `✅ Quiz access ${enabled ? 'enabled' : 'disabled'}.\n\nUser ID: \`${userId}\`\nGroup ID: \`${groupId}\``, parse_mode: 'Markdown', reply_markup: backToAdmins(groupId) });
  }
  return true;
}

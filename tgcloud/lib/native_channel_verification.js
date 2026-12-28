import { db } from 'sdk';
import { safeSlice } from './config.js';

const channelTypes = new Set(['channel', 'supergroup', 'group']);
const usernameOf = (name) => String(name || '').replace(/^@/, '').toLowerCase();

export async function verifyWhisperChannel(client, userId, target, currentChatId = 0) {
  const id = Number(target.id || 0);
  const username = usernameOf(target.username);
  if (!(userId > 0) || (id >= 0 && !username)) return { authorized: false, channel: false };
  const findLink = (knownId, alias) => db.get(
    'SELECT channel_id FROM wh_channel_links WHERE user_id = :user AND ' +
    (knownId < 0 ? 'channel_id = :channel' : 'LOWER(channel_username) = :channel'),
    { ':user': userId, ':channel': knownId < 0 ? knownId : alias },
  ).catch(() => null);
  const savedId = id < 0 ? await findLink(id, username) : null;
  if (savedId) return { authorized: true, channel: true, ref: String(savedId.channel_id) };

  const ref = id < 0 ? id : '@' + username;
  const chat = await client.getChat({ chat_id: ref }).catch(() => null);
  if (chat && !channelTypes.has(chat.type)) return { authorized: false, channel: false };
  const channelId = chat?.id < 0 ? chat.id : id;
  if (!(channelId < 0)) {
    const savedAlias = !chat && username ? await findLink(0, username) : null;
    return savedAlias ? { authorized: true, channel: true, ref: String(savedAlias.channel_id) }
      : { authorized: false, channel: false };
  }
  const canonical = String(channelId);
  if (channelId !== id && await findLink(channelId, username)) {
    return { authorized: true, channel: true, ref: canonical };
  }

  let role;
  try {
    const member = await client.getChatMember({ chat_id: channelId, user_id: userId });
    if (['creator', 'administrator'].includes(member?.status)) role = member.status;
  } catch {
    if (currentChatId && currentChatId === chat?.linked_chat_id) {
      const linked = await client.getChatMember({ chat_id: currentChatId, user_id: userId }).catch(() => null);
      if (linked?.status === 'creator') role = 'linked_creator';
    }
  }
  if (!role) return { authorized: false, channel: true, ref: canonical };
  await db.run(
    'INSERT INTO wh_channel_links (channel_id, user_id, channel_username, channel_title, role, verified_via, linked_at) ' +
    "VALUES (:id, :user, :name, :title, :role, 'telegram_api', :at) " +
    'ON CONFLICT(channel_id, user_id) DO UPDATE SET channel_username = COALESCE(NULLIF(excluded.channel_username, \'\'), channel_username), ' +
    "channel_title = COALESCE(NULLIF(excluded.channel_title, ''), channel_title), role = excluded.role, verified_via = excluded.verified_via, linked_at = excluded.linked_at",
    { ':id': channelId, ':user': userId, ':name': usernameOf(chat?.username || username),
      ':title': safeSlice(chat?.title || target.label || '', 90), ':role': role, ':at': Date.now() / 1000 },
  );
  return { authorized: true, channel: true, ref: canonical };
}

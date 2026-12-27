import { db } from 'sdk';

export const MEMORY_HOURS = 24 * 7;
export const DEFAULT_MEMORY_LIMIT = 25;
const cutoff = () => new Date(Date.now() - MEMORY_HOURS * 3600000).toISOString().replace('Z', '');
export async function cleanupGroupMemory(groupId = null) {
  const result = await db.run('DELETE FROM group_ai_memory WHERE julianday(created_at)<julianday(:cutoff)' + (groupId === null ? '' : ' AND group_id=:gid'), { ':cutoff': cutoff(), ...(groupId === null ? {} : { ':gid': groupId }) });
  return result.rowsAffected || 0;
}
export async function saveGroupMessage(groupId, userId, userName, username, messageText) {
  const text = String(messageText || '').trim();
  if (!text) return;
  await cleanupGroupMemory(groupId);
  await db.run('INSERT INTO group_ai_memory(group_id,user_id,user_name,username,message_text,created_at) VALUES (:gid,:uid,:name,:username,:text,:at)', { ':gid': groupId, ':uid': userId, ':name': userName || 'Unknown User', ':username': username ?? null, ':text': text, ':at': new Date().toISOString().replace('Z', '') });
}
export async function getGroupMemory(groupId, limit = DEFAULT_MEMORY_LIMIT) {
  const rows = await db.all('SELECT * FROM group_ai_memory WHERE group_id=:gid AND julianday(created_at)>=julianday(:cutoff) ORDER BY created_at DESC LIMIT :limit', { ':gid': groupId, ':cutoff': cutoff(), ':limit': limit });
  return rows.reverse();
}
export async function getMemberGroupMemory(groupId, userId, limit = 8) {
  const rows = await db.all('SELECT * FROM group_ai_memory WHERE group_id=:gid AND user_id=:uid AND julianday(created_at)>=julianday(:cutoff) ORDER BY created_at DESC LIMIT :limit', { ':gid': groupId, ':uid': userId, ':cutoff': cutoff(), ':limit': Math.max(1, Math.min(Math.trunc(Number(limit)), 20)) });
  return rows.reverse();
}
export async function formatGroupMemory(groupId, limit = DEFAULT_MEMORY_LIMIT) {
  return (await getGroupMemory(groupId, limit)).map(row => ({
    user_id: row.user_id, user_name: row.user_name, username: row.username, message: row.message_text,
    created_at: String(row.created_at).replace(' ', 'T').replace(/\.000$/, '').replace(/\.(\d{1,5})$/, (_, digits) => '.' + digits.padEnd(6, '0')),
  }));
}

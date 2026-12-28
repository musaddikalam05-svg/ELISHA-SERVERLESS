import { db } from 'sdk';
import { api } from './tg_api.js';
import { isOwner } from './config.js';

export const ROLE_RANK = {"admin": 1, "group_owner": 2, "bot_owner": 3};
export const SETTINGS_MENU_CB_PREFIXES = ["menu_settings", "settings_group:", "settings_section:", "settings_quiz_polls:", "quizpoll_action:", "settings_engagement:", "engagement_action:", "settings_welcome:", "welcome_action:", "settings_chatty_ai:", "chatty_action:", "settings_leave:", "leave_action:", "settings_antispam:", "antispam_action:", "qr_settings:", "bw_settings:", "flood_settings:", "link_settings:", "sticker_delete:", "settings_utility:", "utility_action:", "settings_broadcast:", "broadcast_action:", "settings_moderation:", "moderation_action:", "settings_mute:", "mute_action:", "settings_ban:", "ban_action:", "settings_warnings:", "warnings_action:", "settings_emergency_mute:", "emergency_mute_action:", "total_silence_action:", "settings_daymode:", "daymode_detail:", "daymode_edit:", "daymode_admins:", "daymode_custom:", "daymode_action:", "daymode_btn:", "settings_nightmode:", "nightmode_detail:", "nightmode_edit:", "nightmode_admins:", "nightmode_custom:", "nightmode_action:", "nightmode_btn:", "menu_modes", "mode_group:", "mode_night_", "mode_class_"];
export const NO_ACCESS_ALERT = "✨ Only group admins with 'Change Group Info' permission can use Settings.";
export const STICKER_BAN_OWNER_ALERT = "✨ Only the Bot Owner can manage Sticker Ban.";

const roleCache = new Map(), botCache = new Map();
let cachedMe = null;
async function getBotMe() { return cachedMe || (cachedMe = await api.getMe()); }
const chars = (value, n) => Array.from(String(value)).slice(0, n).join('');
export const normStatus = member => String(member?.status ?? member?.value ?? member ?? '').trim().toLowerCase().split('.').at(-1);
export const isSettingsCallback = data => SETTINGS_MENU_CB_PREFIXES.some(prefix => String(data || '').startsWith(prefix));
export const extractSettingsGroupId = data => {
  const token = String(data || '').split(':').find(part => /^-\d+$/.test(part));
  return token ? Number(token) : null;
};
export function clearSettingsRoleCache(groupId = null, userId = null) {
  if (groupId === null && userId === null) { roleCache.clear(); botCache.clear(); return; }
  if (groupId !== null && userId !== null) roleCache.delete(`${groupId}:${userId}`);
  else if (groupId !== null) {
    botCache.delete(Number(groupId));
    for (const key of roleCache.keys()) if (key.startsWith(`${groupId}:`)) roleCache.delete(key);
  }
}
function remember(cache, key, value) {
  cache.set(key, { at: Date.now(), value });
  if (cache.size > 800) {
    for (const [k, v] of cache) if (Date.now() - v.at > 45000) cache.delete(k);
    if (cache.size > 800) for (const k of [...cache.keys()].slice(0, 400)) cache.delete(k);
  }
  return value;
}
async function botIsAdmin(groupId, force) {
  const cached = botCache.get(groupId);
  if (!force && cached && Date.now() - cached.at < 45000) return cached.value;
  try {
    const me = await getBotMe();
    const member = await api.getChatMember({ chat_id: groupId, user_id: me.id });
    return remember(botCache, groupId, ['administrator', 'creator', 'owner'].includes(normStatus(member)));
  } catch { return false; }
}
export async function getSettingsActorRole(groupId, userId, { force = false } = {}) {
  if (!userId) return null;
  const uid = Number(userId), gid = Number(groupId);
  if (await isOwner(uid)) return 'bot_owner';
  if (uid === 1087968824) return null;
  const key = `${gid}:${uid}`, cached = roleCache.get(key);
  if (!force && cached && Date.now() - cached.at < 45000) return cached.value;
  if (!(await botIsAdmin(gid, force))) return remember(roleCache, key, null);
  let role = null;
  try {
    const member = await api.getChatMember({ chat_id: gid, user_id: uid });
    const status = normStatus(member);
    if (['creator', 'owner'].includes(status)) role = 'group_owner';
    else if (status === 'administrator' && member.can_change_info) role = 'admin';
  } catch { /* Python denies access when Telegram cannot resolve a role. */ }
  return remember(roleCache, key, role);
}
const presentCache = new Map();
async function botIsPresent(groupId, meId) {
  const cached = presentCache.get(groupId);
  if (cached && Date.now() - cached.at < 300000) return cached.value;
  try {
    const member = await api.getChatMember({ chat_id: groupId, user_id: meId });
    const status = normStatus(member);
    const ok = ['creator', 'owner', 'administrator', 'member'].includes(status) || (status === 'restricted' && Boolean(member?.is_member));
    return remember(presentCache, groupId, ok);
  } catch {
    return remember(presentCache, groupId, false);
  }
}

export async function getAccessibleSettingsGroups(userId, storedGroups) {
  const byTitle = (a, b) => {
    const x = String(a.title || a.name || '').toLowerCase(), y = String(b.title || b.name || '').toLowerCase();
    return x < y ? -1 : x > y ? 1 : 0;
  };
  const owner = await isOwner(userId);
  const me = owner ? await getBotMe().catch(() => null) : null;
  const results = [];
  const deadline = Date.now() + 1900;
  let cursor = 0;
  const checkNext = async () => {
    while (cursor < storedGroups.length && Date.now() < deadline) {
      const group = storedGroups[cursor++], gid = Number(group.id || 0);
      if (!gid) continue;
      if (owner) {
        if (me?.id && await botIsPresent(gid, me.id)) results.push(group);
      } else if (await getSettingsActorRole(gid, userId)) {
        results.push(group);
      }
    }
  };
  await Promise.all(Array.from({ length: Math.min(16, storedGroups.length) }, checkNext));
  return results.sort(byTitle);
}
export async function getSettingLock(chatId, key) {
  return db.get('SELECT chat_id,setting_key,setting_label,locked_by_id,locked_by_role,locked_by_name,locked_at FROM settings_toggle_locks WHERE chat_id=:gid AND setting_key=:key', { ':gid': Number(chatId), ':key': String(key) });
}
function lockTimestamp() {
  const d = new Date(Date.now() + 19800000);
  const month = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][d.getUTCMonth()];
  const pad = n => String(n).padStart(2, '0');
  return `${pad(d.getUTCDate())} ${month} ${d.getUTCFullYear()}, ${pad(d.getUTCHours() % 12 || 12)}:${pad(d.getUTCMinutes())} ${d.getUTCHours() < 12 ? 'AM' : 'PM'} IST`;
}
export async function recordSettingEnabled(chatId, key, label, actorId, role, name) {
  // Check the rank in the same SQLite UPSERT so concurrent lower-rank writers cannot downgrade it.
  await db.run(`INSERT INTO settings_toggle_locks (chat_id,setting_key,setting_label,locked_by_id,locked_by_role,locked_by_name,locked_at)
    VALUES (:gid,:key,:label,:uid,:role,:name,:at)
    ON CONFLICT(chat_id,setting_key) DO UPDATE SET setting_label=excluded.setting_label,locked_by_id=excluded.locked_by_id,locked_by_role=excluded.locked_by_role,locked_by_name=excluded.locked_by_name,locked_at=excluded.locked_at
    WHERE CASE excluded.locked_by_role WHEN 'bot_owner' THEN 3 WHEN 'group_owner' THEN 2 WHEN 'admin' THEN 1 ELSE 0 END >= CASE settings_toggle_locks.locked_by_role WHEN 'bot_owner' THEN 3 WHEN 'group_owner' THEN 2 WHEN 'admin' THEN 1 ELSE 0 END`,
  { ':gid': Number(chatId), ':key': String(key), ':label': chars(label || key, 60), ':uid': Number(actorId), ':role': role || 'admin', ':name': chars(name || `User ${actorId}`, 36), ':at': lockTimestamp() });
}
export async function clearSettingLock(chatId, key) {
  await db.run('DELETE FROM settings_toggle_locks WHERE chat_id=:gid AND setting_key=:key', { ':gid': Number(chatId), ':key': String(key) });
}
export async function checkCanDisableSetting(chatId, key, label, actorId, role, actionVerb = 'turn it OFF') {
  if (role === 'bot_owner') return [true, ''];
  const lock = await getSettingLock(chatId, key);
  if (!lock) return [true, ''];
  const lockedRole = lock.locked_by_role || 'admin', name = String(lock.locked_by_name || 'Admin').trim();
  label = String(label || lock.setting_label || 'This setting').trim();
  let reason;
  if (lockedRole === 'bot_owner') reason = `${label} was turned ON by the Bot Owner (${name}).\nOnly the Bot Owner can ${actionVerb}.`;
  else if (lockedRole === 'group_owner') {
    if (role === 'group_owner') return [true, ''];
    reason = `${label} was turned ON by the Group Owner (${name}).\nOnly the Group Owner or Bot Owner can ${actionVerb}.`;
  } else {
    if (role === 'group_owner' || Number(actorId) === lock.locked_by_id) return [true, ''];
    reason = `${label} was turned ON by ${name} (Admin).\nOnly ${name}, the Group Owner, or Bot Owner can ${actionVerb}.`;
  }
  return [false, chars(`✨ Locked!\n\n${reason}`, 198)];
}
export async function enforceToggleLock(cq, chatId, key, label, turningOn) {
  if (!cq.from) return false;
  const role = await getSettingsActorRole(chatId, cq.from.id);
  let allowed = Boolean(role), reason = NO_ACCESS_ALERT;
  if (role) {
    if (turningOn) {
      const user = cq.from;
      const name = [user.first_name, user.last_name].filter(Boolean).join(' ').trim() || user.full_name || user.username || String(user.id);
      await recordSettingEnabled(chatId, key, label, user.id, role, chars(name, 32));
      return true;
    }
    [allowed, reason] = await checkCanDisableSetting(chatId, key, label, cq.from.id, role);
    if (allowed) { await clearSettingLock(chatId, key); return true; }
  }
  await api.answerCallbackQuery({ callback_query_id: cq.id, text: reason, show_alert: true }).catch(() => {});
  return false;
}
export async function enforceParentLock(cq, chatId, key, label) {
  if (!cq.from) return false;
  const role = await getSettingsActorRole(chatId, cq.from.id);
  const [allowed, reason] = role ? await checkCanDisableSetting(chatId, key, label, cq.from.id, role, 'change this setting') : [false, NO_ACCESS_ALERT];
  if (!allowed) await api.answerCallbackQuery({ callback_query_id: cq.id, text: reason, show_alert: true }).catch(() => {});
  return allowed;
}
export const advToggleIsTurningOn = (key, value) => ['media_', 'alpha_', 'permission_'].some(p => String(key).startsWith(p)) || key === 'forwards_allowed' ? !Boolean(value) : Boolean(value);

// Pending input is re-authorized at consumption, not merely when the prompt was opened.
// No callback answer is sent from a message consumer.
export async function canApplySettingsInput(chatId, userId, parentKey = null, parentLabel = '') {
  const role = await getSettingsActorRole(chatId, userId, { force: true });
  if (!role) return false;
  return parentKey ? (await checkCanDisableSetting(chatId, parentKey, parentLabel, userId, role, 'change this setting'))[0] : true;
}

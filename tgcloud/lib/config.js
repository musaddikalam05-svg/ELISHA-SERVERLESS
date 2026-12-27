import { db, kv, tasks } from 'sdk';
import { api } from './tg_api.js';
import { eq, and } from 'sdk/db';
import { advancedGroupSettings, kvStore } from '../schema.js';

export const DEFAULT_OWNER_IDS = [8949872235, 8735384132];
export const PRIMARY_OWNER_ID = 8949872235;
export const ENGINE_VERSION = 'v125-elisha-exact-parity';
const ENV_KV_KEY = 'elisha:env_map';

// Compat exports so legacy revision-3 modules (e.g. lib/state.js) never throw on push
export const CONFIG = {
  ownerIds: DEFAULT_OWNER_IDS,
  botUsername: 'Elisha_m_bot',
  mainBotBaseUrl: '',
  webhookSecret: '',
  hfToken: '',
  followupDelaySec: 25,
  staticDisabledGroups: [],
};

export function getMainUrls() {
  return { whUrl: '', baseUrl: '' };
}

export function safeSlice(str, maxChars = 64) {
  return Array.from(String(str ?? ''))
    .filter((c) => c.length === 2 || !/[\uD800-\uDFFF]/.test(c))
    .slice(0, maxChars)
    .join('');
}

export function escapeHtml(str) {
  return String(str ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;');
}

export function nowSec() {
  return Math.floor(Date.now() / 1000);
}

export async function safeRun(queryObj) {
  try {
    if (queryObj && typeof queryObj.run === 'function') {
      return await queryObj.run();
    }
    return await queryObj;
  } catch {
    return null;
  }
}

export async function safeKvDel(key) {
  try {
    if (typeof kv.del === 'function') await kv.del(key);
    else if (typeof kv.delete === 'function') await kv.delete(key);
    else if (typeof kv.remove === 'function') await kv.remove(key);
    else await kv.set(key, null, { ttl: 1 });
  } catch {
    // ignore
  }
}

const MONTHS_SHORT = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

export function getIstParts(dateObj = new Date()) {
  const istMs = dateObj.getTime() + 5.5 * 3600 * 1000;
  const d = new Date(istMs);
  const year = d.getUTCFullYear();
  const monthIdx = d.getUTCMonth();
  const month = String(monthIdx + 1).padStart(2, '0');
  const day = String(d.getUTCDate()).padStart(2, '0');
  const hour = d.getUTCHours();
  const minute = d.getUTCMinutes();
  const ampm = hour < 12 ? 'AM' : 'PM';
  const hr12 = String(hour % 12 || 12).padStart(2, '0');
  const minStr = String(minute).padStart(2, '0');
  return {
    dayKey: `${year}-${month}-${day}`,
    minuteOfDay: hour * 60 + minute,
    hour,
    minute,
    prettyIst: `${day} ${MONTHS_SHORT[monthIdx]}, ${hr12}:${minStr} ${ampm} IST`,
    label: `${day}-${month}-${year} ${String(hour).padStart(2, '0')}:${minStr} IST`,
  };
}

export function formatMinuteClock(totalMin) {
  const m = ((Number(totalMin) || 0) % 1440 + 1440) % 1440;
  const hr = Math.floor(m / 60);
  const mn = m % 60;
  const suffix = hr < 12 ? 'AM' : 'PM';
  const dh = hr % 12 || 12;
  return `${dh}:${String(mn).padStart(2, '0')} ${suffix}`;
}

export async function getEnvMap() {
  const cached = await kv.get(ENV_KV_KEY).catch(() => null);
  if (cached && typeof cached === 'object') return cached;
  const row = await db.select().from(kvStore).where(eq(kvStore.k, ENV_KV_KEY)).get().catch(() => null);
  if (row && row.v && typeof row.v === 'object') {
    await kv.set(ENV_KV_KEY, row.v).catch(() => {});
    return row.v;
  }
  return {};
}

export async function setEnvMap(partial) {
  const cur = await getEnvMap();
  const next = { ...cur, ...partial };
  await kv.set(ENV_KV_KEY, next).catch(() => {});
  await safeRun(
    db
      .insert(kvStore)
      .values({ k: ENV_KV_KEY, v: next })
      .onConflictDoUpdate({ target: kvStore.k, set: { v: next } })
  );
  return next;
}

export async function getEnv(key, fallback = '') {
  const m = await getEnvMap();
  const v = m[key];
  return v != null && String(v).trim() !== '' ? String(v).trim() : fallback;
}

function parseOwnerList(value) {
  if (Array.isArray(value)) return value.flatMap(parseOwnerList);
  return String(value ?? '').split(/[;, ]+/).filter(x => /^\d+$/.test(x)).map(Number).filter(Number.isSafeInteger);
}

export async function getOwnerIds() {
  // Serverless configuration replaces Python's live .env file.
  const env = await getEnvMap();
  const ids = [...new Set(['OWNER_ID','ELISHA_OWNER_ID','OWNER_IDS','ELISHA_OWNER_IDS'].flatMap(key => parseOwnerList(env[key])))];
  return ids.length ? ids : [...DEFAULT_OWNER_IDS];
}

function ownerInteger(value) {
  if (typeof value === 'boolean' || value == null || !['string','number','bigint'].includes(typeof value)) return null;
  if (typeof value === 'string' && !/^[+-]?\d+$/.test(value.trim())) return null;
  const n = Number(value);
  return Number.isFinite(n) && Number.isSafeInteger(Math.trunc(n)) ? Math.trunc(n) : null;
}

export async function isOwner(userId) {
  const uid = ownerInteger(userId);
  return uid !== null && (await getOwnerIds()).includes(uid);
}

export async function getPrimaryOwnerId() {
  return (await getOwnerIds())[0];
}

export async function isSameOrOwner(value, target) {
  if (value === target || (typeof value === 'boolean' && typeof target === 'number' && Number(value) === target) || (typeof target === 'boolean' && typeof value === 'number' && Number(target) === value)) return true;
  const a=ownerInteger(value), b=ownerInteger(target);
  if (a === null || b === null) return false;
  if (a === b) return true;
  const ids=await getOwnerIds();
  return ids.includes(a) && ids.includes(b);
}

export async function isChatAdmin(chatId, userId) {
  if (await isOwner(userId)) return true;
  try {
    const m = await api.getChatMember({ chat_id: chatId, user_id: userId });
    return Boolean(m && (m.status === 'administrator' || m.status === 'creator'));
  } catch {
    return false;
  }
}

export async function canManageGroupSettings(chatId, userId) {
  if (await isOwner(userId)) return true;
  try {
    const m = await api.getChatMember({ chat_id: chatId, user_id: userId });
    if (!m) return false;
    if (m.status === 'creator') return true;
    return m.status === 'administrator' && Boolean(m.can_change_info);
  } catch {
    return false;
  }
}

export async function getGroupSetting(chatId, key, fallback = '') {
  const row = await db
    .select()
    .from(advancedGroupSettings)
    .where(and(eq(advancedGroupSettings.chatId, chatId), eq(advancedGroupSettings.settingKey, key)))
    .get().catch(() => null);
  return row ? row.settingValue : fallback;
}

export async function setGroupSetting(chatId, key, value) {
  const val = typeof value === 'string' ? value : JSON.stringify(value);
  const ts = nowSec();
  await safeRun(
    db
      .insert(advancedGroupSettings)
      .values({ chatId, settingKey: key, settingValue: val, updatedAt: ts })
      .onConflictDoUpdate({
        target: [advancedGroupSettings.chatId, advancedGroupSettings.settingKey],
        set: { settingValue: val, updatedAt: ts },
      })
  );
}

export async function getGroupSettingsMap(chatId) {
  const rows = await db
    .select()
    .from(advancedGroupSettings)
    .where(eq(advancedGroupSettings.chatId, chatId))
    .all().catch(() => []);
  const out = {};
  for (const r of rows) out[r.settingKey] = r.settingValue;
  return out;
}

export function parseBoolSetting(raw, defVal = false) {
  if (raw === undefined || raw === null || raw === '') return defVal;
  const s = String(raw).trim().toLowerCase();
  if (['1', 'true', 'yes', 'on'].includes(s)) return true;
  if (['0', 'false', 'no', 'off'].includes(s)) return false;
  return defVal;
}

export async function sendTempReply(chatId, text, { replyTo = null, threadId = null, deleteAfterSec = 15, replyMarkup = null } = {}) {
  try {
    const params = {
      chat_id: chatId,
      text,
      parse_mode: 'HTML',
      disable_web_page_preview: true,
    };
    if (replyTo) params.reply_to_message_id = replyTo;
    if (threadId) params.message_thread_id = threadId;
    if (replyMarkup) params.reply_markup = replyMarkup;
    const sent = await api.sendMessage(params);
    if (deleteAfterSec > 0 && sent && sent.message_id) {
      await tasks.enqueue('delete_msg', { chatId, messageId: sent.message_id }, { delay: deleteAfterSec }).catch(() => {});
    }
    return sent;
  } catch {
    return null;
  }
}

export async function notifyOwnerDm(text, replyMarkup = null) {
  const oid = await getPrimaryOwnerId();
  try {
    const params = {
      chat_id: oid,
      text: safeSlice(text, 4090),
      parse_mode: 'HTML',
      disable_web_page_preview: true,
    };
    if (replyMarkup) params.reply_markup = replyMarkup;
    return await api.sendMessage(params);
  } catch {
    return null;
  }
}

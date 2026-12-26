import { fetch } from 'sdk';
import { getEnv, setEnvMap } from './config.js';

export async function setWorkerConfig(url, secret) {
  const cleanUrl = String(url || '').trim().replace(/\/+$/, '');
  const cleanSec = String(secret || '').trim();
  await setEnvMap({ WORKER_URL: cleanUrl, WORKER_SECRET: cleanSec });
  return { url: cleanUrl, secretSet: Boolean(cleanSec) };
}

export async function callWorker(action, data = {}) {
  const base = (await getEnv('WORKER_URL')).replace(/\/+$/, '');
  const secret = await getEnv('WORKER_SECRET');
  if (!base) {
    return { ok: false, error: 'Railway Worker URL not configured. Use /setworker <url> <secret>' };
  }
  try {
    const resp = await fetch(`${base}/action`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(secret ? { 'X-Worker-Secret': secret } : {}),
      },
      body: JSON.stringify({ action, data }),
    });
    return await resp.json().catch(() => ({ ok: false, error: `HTTP ${resp.status}` }));
  } catch (e) {
    return { ok: false, error: `Worker unreachable: ${e?.message || String(e)}` };
  }
}

export const workerPing = () => callWorker('ping');
export const workerDemoteBot = (chatId, botId, kick = true) =>
  callWorker('demote_bot', { chat_id: chatId, bot_id: botId, kick });
export const workerNeutralizeAdmin = (chatId, userId) =>
  callWorker('neutralize_admin', { chat_id: chatId, user_id: userId });
export const workerResolveEntity = (ref, includeBio = true) =>
  callWorker('resolve_entity', { ref, include_bio: includeBio });
export const workerTopicDelete = (payload) => callWorker('topic_delete', payload);
export const workerScanDeleted = (chatId, kick = false) =>
  callWorker('scan_deleted', { chat_id: chatId, kick });
export const workerProfileClone = (target) => callWorker('profile_clone', { target });
export const workerProfileRestore = () => callWorker('profile_restore', {});

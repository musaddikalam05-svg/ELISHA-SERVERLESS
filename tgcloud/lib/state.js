import { fetch, cache, kv } from 'sdk';
import { CONFIG, getMainUrls } from './config.js';

const CFG_KEY = 'elisha:cfg:v1';
const MODE_KEY = 'elisha:edge_mode:v1';
const L1_TTL_MS = 900000; // 30s in-isolate RAM cache -> 0ms lookup on hot path!

let memMode = null;
let memModeExp = 0;

let memCfg = null;
let memCfgExp = 0;

export const NO_FALLBACK_RETRY_BUCKETS = new Set([
  'blocked',
  'deactivated',
  'bot_applicant',
  'auth',
]);

export function classifyTelegramError(code, desc, retryAfterSec = 0) {
  const rawDesc = String(desc || `HTTP ${code}`).trim();
  const dl = rawDesc.toLowerCase();

  if (dl.includes('blocked by the user')) {
    return {
      bucket: 'blocked',
      detail: 'Forbidden: bot was blocked by the user (User blocked bot)',
    };
  }
  if (dl.includes('user is deactivated')) {
    return {
      bucket: 'deactivated',
      detail: 'Forbidden: user is deactivated (Account deleted/banned)',
    };
  }
  if (dl.includes("can't initiate conversation") || dl.includes('cannot initiate conversation')) {
    return {
      bucket: 'race_or_closed',
      detail: "Forbidden: bot can't initiate conversation (Request closed/not started)",
    };
  }
  if (dl.includes("can't send messages to bots")) {
    return {
      bucket: 'bot_applicant',
      detail: "Forbidden: bot can't send messages to bots (Applicant is bot)",
    };
  }
  if (dl.includes('chat not found') || dl.includes('peer_id_invalid') || dl.includes('user not found')) {
    return {
      bucket: 'invalid_peer',
      detail: 'Bad Request: chat not found (Request expired/canceled)',
    };
  }
  if (code === 429 || dl.includes('too many requests')) {
    const raText = retryAfterSec > 0 ? ` (${retryAfterSec}s)` : '';
    return {
      bucket: 'rate_limit',
      detail: `RetryAfter: Telegram rate limit${raText}`,
    };
  }
  if (code === 401 || dl.includes('unauthorized')) {
    return {
      bucket: 'auth',
      detail: 'Unauthorized: BOT_TOKEN invalid/revoked',
    };
  }
  const prefix = code === 403 ? 'Forbidden' : code === 400 ? 'BadRequest' : `TG${code}`;
  const combined =
    dl.startsWith('forbidden') || dl.startsWith('bad request') ? rawDesc : `${prefix}: ${rawDesc}`;
  return {
    bucket: 'other',
    detail: combined.slice(0, 100),
  };
}

// Synchronous 0ms L1 RAM lookup (returns null only on cold isolate or after 30s)
export function getHotStateSync() {
  const now = Date.now();
  if (memMode !== null && memCfg !== null && now < memModeExp && now < memCfgExp) {
    return { mode: memMode, cfg: memCfg };
  }
  return null;
}

export async function getEdgeMode() {
  const now = Date.now();
  if (memMode !== null && now < memModeExp) return memMode;
  try {
    const c = await cache.get(MODE_KEY);
    if (c === 'on' || c === 'off') {
      memMode = c;
      memModeExp = now + L1_TTL_MS;
      return c;
    }
  } catch (_) {}
  try {
    const v = await kv.get(MODE_KEY);
    const mode = v === 'off' ? 'off' : 'on';
    memMode = mode;
    memModeExp = now + L1_TTL_MS;
    try { await cache.set(MODE_KEY, mode, { ttl: 60 }); } catch (_) {}
    return mode;
  } catch (_) {
    return 'on';
  }
}

export async function setEdgeMode(mode) {
  const clean = mode === 'off' ? 'off' : 'on';
  memMode = clean;
  memModeExp = Date.now() + L1_TTL_MS;
  try { await kv.set(MODE_KEY, clean); } catch (_) {}
  try { await cache.set(MODE_KEY, clean, { ttl: 60 }); } catch (_) {}
  return clean;
}

export async function getCachedCfg() {
  const now = Date.now();
  if (memCfg !== null && now < memCfgExp) return memCfg;
  try {
    const c = await cache.get(CFG_KEY);
    if (c && typeof c === 'object') {
      memCfg = c;
      memCfgExp = now + L1_TTL_MS;
      return c;
    }
  } catch (_) {}
  try {
    const persisted = await kv.get(CFG_KEY);
    if (persisted && typeof persisted === 'object') {
      memCfg = persisted;
      memCfgExp = now + L1_TTL_MS;
      try { await cache.set(CFG_KEY, persisted, { ttl: 60 }); } catch (_) {}
      return persisted;
    }
  } catch (_) {}
  const fallback = {
    ok: false,
    enabled: true,
    disabled_groups: [],
    jcap_skip_groups: [],
    bot_username: CONFIG.botUsername,
    synced_at: 0,
  };
  memCfg = fallback;
  memCfgExp = now + 5000;
  return fallback;
}

export async function syncConfigFromMain() {
  const { baseUrl } = getMainUrls();
  if (!baseUrl) return { ok: false, reason: 'mainBotBaseUrl not configured' };

  const headers = {};
  if (CONFIG.webhookSecret && !CONFIG.webhookSecret.startsWith('__')) {
    headers['X-Telegram-Bot-Api-Secret-Token'] = CONFIG.webhookSecret;
  }
  if (CONFIG.hfToken && !CONFIG.hfToken.startsWith('__')) {
    headers['Authorization'] = `Bearer ${CONFIG.hfToken}`;
  }

  try {
    const resp = await fetch(`${baseUrl}/edge-sync-cfg`, {
      method: 'GET',
      headers,
    });
    if (resp.status !== 200) {
      return { ok: false, reason: `HTTP ${resp.status}` };
    }
    const data = await resp.json();
    if (!data || !data.ok) {
      return { ok: false, reason: 'bad_payload' };
    }

    const disabledGroups = (Array.isArray(data.disabled_groups) ? data.disabled_groups : [])
      .map(Number)
      .filter(Number.isFinite);

    const jcapSkipGroups = [];
    const jcap = data.jcap && typeof data.jcap === 'object' ? data.jcap : {};
    for (const [k, v] of Object.entries(jcap)) {
      if (Array.isArray(v) && v.some(Boolean)) {
        const gid = Number(k);
        if (Number.isFinite(gid)) jcapSkipGroups.push(gid);
      }
    }

    const cleanUsername = String(data.bot_username || CONFIG.botUsername || 'Elisha_m_bot')
      .trim()
      .replace(/^@/, '');

    const cfgObj = {
      ok: true,
      enabled: Boolean(data.enabled ?? true),
      disabled_groups: disabledGroups,
      jcap_skip_groups: jcapSkipGroups,
      bot_username: cleanUsername || CONFIG.botUsername,
      synced_at: Math.floor(Date.now() / 1000),
    };

    memCfg = cfgObj;
    memCfgExp = Date.now() + L1_TTL_MS;
    try { await kv.set(CFG_KEY, cfgObj); } catch (_) {}
    try { await cache.set(CFG_KEY, cfgObj, { ttl: 120 }); } catch (_) {}
    return cfgObj;
  } catch (err) {
    return { ok: false, reason: String(err?.message || err || 'fetch_error').slice(0, 80) };
  }
}

export async function incrMetric(name, delta = 1) {
  try {
    await kv.incr(`m:${name}`, delta);
  } catch (_) {}
}

export async function setMetricVal(name, val) {
  try {
    await kv.set(`v:${name}`, val);
  } catch (_) {}
}

export async function getAllMetrics() {
  const keys = [
    'm:fired',
    'm:delivered',
    'm:failed',
    'm:total_ms',
    'm:followup_sent',
    'm:followup_pinned',
    'm:followup_skipped',
    'm:fwd_ok',
    'm:fwd_retry',
    'm:fwd_fail',
    'v:last_ms',
    'v:last_err',
  ];
  try {
    const vals = await kv.getMany(keys);
    const fired = Number(vals[0] || 0);
    const totalMs = Number(vals[3] || 0);
    return {
      fired,
      delivered: Number(vals[1] || 0),
      failed: Number(vals[2] || 0),
      avg_ms: fired > 0 ? Math.round(totalMs / fired) : 0,
      followup_sent: Number(vals[4] || 0),
      followup_pinned: Number(vals[5] || 0),
      followup_skipped: Number(vals[6] || 0),
      fwd_ok: Number(vals[7] || 0),
      fwd_retry: Number(vals[8] || 0),
      fwd_fail: Number(vals[9] || 0),
      last_ms: Number(vals[10] || 0),
      last_err: String(vals[11] || ''),
    };
  } catch (_) {
    return {
      fired: 0, delivered: 0, failed: 0, avg_ms: 0,
      followup_sent: 0, followup_pinned: 0, followup_skipped: 0,
      fwd_ok: 0, fwd_retry: 0, fwd_fail: 0, last_ms: 0, last_err: '',
    };
  }
}

import { api, cache, tasks } from 'sdk';
import { CONFIG } from './config.js';
import { buildQuizCard, FOLLOWUP_TEXT } from './quiz.js';
import {
  classifyTelegramError,
  getCachedCfg,
  getEdgeMode,
  getHotStateSync,
  incrMetric,
  NO_FALLBACK_RETRY_BUCKETS,
  setMetricVal,
} from './state.js';
import { forwardPayloadToMain } from './forward.js';

// Set true for 0-await Line-1 fire on cold isolates (never waits for KV/cache before api.sendMessage).
// Put any permanently disabled group IDs into CONFIG.staticDisabledGroups in config.js for 0ms blocking.
const OPTIMISTIC_COLD_FIRE = true;

// L1 In-Isolate 20s dedup map (0ms check before any network call)
const memDedup = new Map();

function checkMemDedup(key, nowMs) {
  const prev = memDedup.get(key) || 0;
  if (nowMs - prev < 20000) return false;
  memDedup.set(key, nowMs);
  if (memDedup.size > 512) {
    const cutoff = nowMs - 30000;
    for (const [k, v] of memDedup.entries()) {
      if (v < cutoff) memDedup.delete(k);
    }
  }
  return true;
}

export async function sendDmDirect(targetId, text, replyMarkup = null) {
  const params = {
    chat_id: Number(targetId),
    text,
    parse_mode: 'HTML',
    link_preview_options: { is_disabled: true },
  };
  if (replyMarkup) {
    params.reply_markup = replyMarkup;
  }

  try {
    const res = await api.sendMessage(params);
    return {
      ok: true,
      messageId: Number(res?.message_id || 0) || null,
      bucket: '',
      errDetail: '',
      retryAfter: 0,
    };
  } catch (err) {
    const code = Number(err?.code || 500);
    const desc = String(err?.description || err?.message || 'sendMessage_failed');
    const retryAfter = Number(err?.parameters?.retry_after || 0);
    const classified = classifyTelegramError(code, desc, retryAfter);
    return {
      ok: false,
      messageId: null,
      bucket: classified.bucket,
      errDetail: classified.detail,
      retryAfter,
    };
  }
}

export async function pinDmLoud(chatId, messageId) {
  if (!chatId || !messageId) return false;
  try {
    await api.pinChatMessage({
      chat_id: Number(chatId),
      message_id: Number(messageId),
      disable_notification: false,
    });
    return true;
  } catch (_) {
    return false;
  }
}

function isEligibleGroup(edgeMode, cfg, chatId) {
  const staticDis = Array.isArray(CONFIG.staticDisabledGroups) ? CONFIG.staticDisabledGroups : [];
  const cfgDis = Array.isArray(cfg?.disabled_groups) ? cfg.disabled_groups : [];
  const jcapSkip = Array.isArray(cfg?.jcap_skip_groups) ? cfg.jcap_skip_groups : [];
  return (
    edgeMode !== 'off' &&
    Boolean(cfg?.enabled ?? true) &&
    !staticDis.includes(chatId) &&
    !cfgDis.includes(chatId) &&
    !jcapSkip.includes(chatId)
  );
}

export async function handleJoinRequest(jr, ctx) {
  const tRecv = Date.now();
  const chatD = jr?.chat || {};
  const fromD = jr?.from || {};
  const chatId = Number(chatD.id || 0);
  const userId = Number(fromD.id || 0);

  if (!chatId || !userId || fromD.is_bot) {
    await forwardPayloadToMain(ctx.update, null, true);
    return;
  }

  // 0ms sync static disable check (zero network calls)
  const staticDis = Array.isArray(CONFIG.staticDisabledGroups) ? CONFIG.staticDisabledGroups : [];
  if (staticDis.includes(chatId)) {
    await forwardPayloadToMain(ctx.update, null, true);
    return;
  }

  const dedupKey = `${chatId}:${userId}`;
  // 0ms L1 RAM dedup check
  if (!checkMemDedup(dedupKey, tRecv)) {
    await forwardPayloadToMain(ctx.update, null, true);
    return;
  }

  const targetDmId = Number(jr.user_chat_id || userId);
  const chatTitle = String(chatD.title || `Group ${chatId}`);
  const firstName = String(fromD.first_name || 'Friend');
  const reqDateSec = Number(jr.date || 0);
  const reqAgeMs = reqDateSec > 0 ? Math.max(0, tRecv - reqDateSec * 1000) : null;

  const hot = getHotStateSync();
  let edgeMode = 'on';
  let cfg = null;
  let dedupPromise = null;
  let res = null;
  let t0 = Date.now();
  let tDone = t0;

  if (hot !== null) {
    // WARM PATH: 0 awaits before api.sendMessage()
    edgeMode = hot.mode;
    cfg = hot.cfg;
    if (!isEligibleGroup(edgeMode, cfg, chatId)) {
      await forwardPayloadToMain(ctx.update, null, true);
      return;
    }

    const botUsername = String(cfg.bot_username || CONFIG.botUsername || 'Elisha_m_bot')
      .trim()
      .replace(/^@/, '');

    t0 = Date.now();
    const { text, markup } = buildQuizCard(firstName, chatTitle, chatId, userId, botUsername);
    const dmPromise = sendDmDirect(targetDmId, text, markup);
    dedupPromise = cache.set(`dedup:${dedupKey}`, 1, { ttl: 20 }).catch(() => {});
    res = await dmPromise;

    if (
      !res.ok &&
      Number(targetDmId) !== Number(userId) &&
      !NO_FALLBACK_RETRY_BUCKETS.has(res.bucket)
    ) {
      res = await sendDmDirect(userId, text, markup);
    }
    tDone = Date.now();
  } else if (OPTIMISTIC_COLD_FIRE) {
    // TURBO COLD PATH: fire api.sendMessage() IMMEDIATELY on Line 1 in parallel with KV/cache reads!
    const botUsername = String(CONFIG.botUsername || 'Elisha_m_bot').trim().replace(/^@/, '');
    t0 = Date.now();
    const { text, markup } = buildQuizCard(firstName, chatTitle, chatId, userId, botUsername);
    const dmPromise = sendDmDirect(targetDmId, text, markup);
    const statePromise = Promise.all([
      getEdgeMode(),
      getCachedCfg(),
      cache.add(`dedup:${dedupKey}`, 1, { ttl: 20 }).catch(() => true),
    ]);

    const [firstRes, [m, c, isFresh]] = await Promise.all([dmPromise, statePromise]);
    edgeMode = m;
    cfg = c;
    res = firstRes;

    // Fallback to userId only if group is eligible & still not a terminal error
    if (
      isFresh &&
      isEligibleGroup(edgeMode, cfg, chatId) &&
      !res.ok &&
      Number(targetDmId) !== Number(userId) &&
      !NO_FALLBACK_RETRY_BUCKETS.has(res.bucket)
    ) {
      res = await sendDmDirect(userId, text, markup);
    }
    tDone = Date.now();

    // If KV says disabled or duplicate and our optimistic DM didn't send, skip metrics/followup
    if ((!isFresh || !isEligibleGroup(edgeMode, cfg, chatId)) && !res.ok) {
      await forwardPayloadToMain(ctx.update, null, true);
      return;
    }
  } else {
    // Safe non-optimistic cold path (kept for easy rollback by setting OPTIMISTIC_COLD_FIRE = false)
    const [m, c, isFresh] = await Promise.all([
      getEdgeMode(),
      getCachedCfg(),
      cache.add(`dedup:${dedupKey}`, 1, { ttl: 20 }).catch(() => true),
    ]);
    edgeMode = m;
    cfg = c;
    if (!isFresh || !isEligibleGroup(edgeMode, cfg, chatId)) {
      await forwardPayloadToMain(ctx.update, null, true);
      return;
    }

    const botUsername = String(cfg.bot_username || CONFIG.botUsername || 'Elisha_m_bot')
      .trim()
      .replace(/^@/, '');
    t0 = Date.now();
    const { text, markup } = buildQuizCard(firstName, chatTitle, chatId, userId, botUsername);
    res = await sendDmDirect(targetDmId, text, markup);

    if (
      !res.ok &&
      Number(targetDmId) !== Number(userId) &&
      !NO_FALLBACK_RETRY_BUCKETS.has(res.bucket)
    ) {
      res = await sendDmDirect(userId, text, markup);
    }
    tDone = Date.now();
  }

  const preDmMs = Math.max(0, t0 - tRecv);
  const dmMs = Math.max(1, tDone - t0);

  const edgeResult = {
    delivered: Boolean(res.ok),
    message_id: res.messageId,
    err_detail: String(res.errDetail || '').slice(0, 140),
    dm_ms: dmMs,
    pre_dm_ms: preDmMs,
    cold_turbo: hot === null && OPTIMISTIC_COLD_FIRE,
    req_age_ms: reqAgeMs,
    fire_path: 'edge_render',
  };

  const delaySec = Math.max(3, Math.min(60, Math.floor(Number(CONFIG.followupDelaySec || 25))));
  const postJobs = [
    forwardPayloadToMain(
      ctx.update,
      { 'X-Elisha-Edge-Result': JSON.stringify(edgeResult) },
      true
    ),
    incrMetric('fired', 1),
    incrMetric('total_ms', dmMs),
    setMetricVal('last_ms', dmMs),
  ];
  if (dedupPromise) postJobs.push(dedupPromise);

  if (res.ok) {
    postJobs.push(incrMetric('delivered', 1));
    postJobs.push(
      tasks
        .enqueue(
          'followupReminder',
          {
            chatId,
            userId,
            targetDmId,
            firedAtMs: tDone,
          },
          { delay: delaySec }
        )
        .catch(() => {})
    );
  } else {
    postJobs.push(incrMetric('failed', 1));
    postJobs.push(setMetricVal('last_err', String(res.errDetail || '').slice(0, 120)));
  }

  await Promise.all(postJobs);
}

export async function runFollowupReminder(input) {
  const chatId = Number(input?.chatId || 0);
  const userId = Number(input?.userId || 0);
  const targetDmId = Number(input?.targetDmId || userId);
  const firedAtMs = Number(input?.firedAtMs || Date.now());
  if (!chatId || !userId) return;

  let startedAt = 0;
  try {
    startedAt = Number((await cache.get(`started:${userId}`)) || 0);
  } catch (_) {}

  const userAlreadyStarted = startedAt >= firedAtMs - 2000;
  let res;
  let dmMs = 1;
  let pinned = false;
  let usedTargetId = targetDmId;

  if (userAlreadyStarted) {
    await incrMetric('followup_skipped', 1);
    res = { ok: true, messageId: null, bucket: '', errDetail: '' };
  } else {
    const tSend = Date.now();
    res = await sendDmDirect(targetDmId, FOLLOWUP_TEXT, null);
    if (
      !res.ok &&
      Number(targetDmId) !== Number(userId) &&
      !NO_FALLBACK_RETRY_BUCKETS.has(res.bucket)
    ) {
      usedTargetId = userId;
      res = await sendDmDirect(userId, FOLLOWUP_TEXT, null);
    }
    dmMs = Math.max(1, Date.now() - tSend);
    await incrMetric('followup_sent', 1);

    if (res.ok && res.messageId) {
      pinned = await pinDmLoud(usedTargetId, res.messageId);
      if (pinned) await incrMetric('followup_pinned', 1);
    }
  }

  const elapsedSec = Math.max(1, Math.round((Date.now() - firedAtMs) / 1000));
  const confirmStatus = userAlreadyStarted
    ? 'started'
    : res.ok
      ? pinned
        ? 'delivered_pinned'
        : 'delivered'
      : 'failed';

  const confirmPayload = {
    elisha_edge_confirm: {
      chat_id: chatId,
      user_id: userId,
      confirmed: Boolean(res.ok),
      status: confirmStatus,
      pinned: Boolean(pinned),
      dm_ms: dmMs,
      elapsed_sec: elapsedSec,
      bucket: String(res.bucket || ''),
      reason: String(res.errDetail || '').slice(0, 140),
    },
  };

  await forwardPayloadToMain(confirmPayload, null, true);
}

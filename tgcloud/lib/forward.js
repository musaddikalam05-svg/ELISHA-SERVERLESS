import { fetch, tasks } from 'sdk';
import { CONFIG, getMainUrls } from './config.js';
import { incrMetric } from './state.js';

export function buildMainHeaders(extraHeaders = null) {
  const hdrs = {
    'Content-Type': 'application/json',
  };
  if (CONFIG.webhookSecret && !CONFIG.webhookSecret.startsWith('__')) {
    hdrs['X-Telegram-Bot-Api-Secret-Token'] = CONFIG.webhookSecret;
  }
  if (CONFIG.hfToken && !CONFIG.hfToken.startsWith('__')) {
    hdrs['Authorization'] = `Bearer ${CONFIG.hfToken}`;
  }
  if (extraHeaders && typeof extraHeaders === 'object') {
    for (const [k, v] of Object.entries(extraHeaders)) {
      if (v !== undefined && v !== null) hdrs[k] = String(v);
    }
  }
  return hdrs;
}

export async function forwardPayloadToMain(payloadObj, extraHeaders = null, allowRetryEnqueue = true) {
  const { whUrl } = getMainUrls();
  if (!whUrl || !payloadObj) return false;

  const headers = buildMainHeaders(extraHeaders);
  const body = JSON.stringify(payloadObj);

  try {
    const resp = await fetch(whUrl, {
      method: 'POST',
      headers,
      body,
    });
    if (resp.status < 500) {
      await resp.text().catch(() => '');
      return true;
    }
  } catch (_) {
    // Render restarting or transient network error -> retry via task
  }

  if (allowRetryEnqueue) {
    try {
      await tasks.enqueue(
        'forwardUpdate',
        {
          payload: payloadObj,
          extraHeaders: extraHeaders || {},
          attempt: 1,
        },
        { delay: 1 }
      );
      await incrMetric('fwd_retry', 1);
      return false;
    } catch (_) {}
  }
  await incrMetric('fwd_fail', 1);
  return false;
}

export async function forwardUpdate(ctx, extraHeaders = null) {
  const upd = ctx?.update;
  if (!upd) return false;
  return await forwardPayloadToMain(upd, extraHeaders, true);
}

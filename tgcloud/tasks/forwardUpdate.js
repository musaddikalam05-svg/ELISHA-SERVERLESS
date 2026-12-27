import { isPowerEnabled } from '../lib/power.js';
import { tasks } from 'sdk';
import { forwardPayloadToMain } from '../lib/forward.js';
import { incrMetric } from '../lib/state.js';

const RETRY_DELAYS = [1, 2, 4, 8];

export default async function (input, ctx) {
  if (!await isPowerEnabled()) return;
  const payload = input?.payload;
  const extraHeaders = input?.extraHeaders || null;
  const attempt = Number(input?.attempt || 1);
  if (!payload) return;

  const ok = await forwardPayloadToMain(payload, extraHeaders, false);
  if (ok) {
    await incrMetric('fwd_ok', 1);
    return;
  }

  if (attempt < RETRY_DELAYS.length) {
    const nextDelay = RETRY_DELAYS[attempt];
    try {
      await tasks.enqueue(
        ctx.task?.name || 'forwardUpdate',
        { payload, extraHeaders, attempt: attempt + 1 },
        { delay: nextDelay }
      );
      return;
    } catch (_) {}
  }
  await incrMetric('fwd_fail', 1);
}

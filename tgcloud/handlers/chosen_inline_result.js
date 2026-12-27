import { isPowerEnabled } from '../lib/power.js';
import { forwardUpdate } from '../lib/forward.js';

export default async function (_payload, ctx) {
  if (!await isPowerEnabled()) return;
  await forwardUpdate(ctx);
}

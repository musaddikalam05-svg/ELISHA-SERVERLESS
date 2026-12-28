import { protectUpdate } from '../lib/runtime_ready.js';
import { isPowerEnabled } from '../lib/power.js';
import { forwardUpdate } from '../lib/forward.js';

async function handleUpdate (_payload, ctx) {
  if (!await isPowerEnabled()) return;
  await forwardUpdate(ctx);
}

export default protectUpdate('message_reaction_count', handleUpdate);

import { protectUpdate } from '../lib/runtime_ready.js';
import { isPowerEnabled } from '../lib/power.js';
import { checkGroupMessageGuards } from '../lib/moderation.js';

async function handleUpdate (msg) {
  if (!await isPowerEnabled()) return;
  if (['group', 'supergroup'].includes(msg?.chat?.type)) {
    await checkGroupMessageGuards(msg, true);
  }
}

export default protectUpdate('edited_message', handleUpdate);

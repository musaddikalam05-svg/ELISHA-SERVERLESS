import { isPowerEnabled } from '../lib/power.js';
import { checkGroupMessageGuards } from '../lib/moderation.js';

export default async function (msg) {
  if (!await isPowerEnabled()) return;
  if (['group', 'supergroup'].includes(msg?.chat?.type)) {
    await checkGroupMessageGuards(msg, true);
  }
}

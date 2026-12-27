import { isPowerEnabled } from '../lib/power.js';
import { runFollowupReminder } from '../lib/join_verify.js';

export default async function (input) {
  if (!await isPowerEnabled()) return;
  await runFollowupReminder(input);
}

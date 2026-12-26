import { runFollowupReminder } from '../lib/join_verify.js';

export default async function (input) {
  await runFollowupReminder(input);
}

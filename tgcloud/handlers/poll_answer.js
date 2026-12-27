import { recordStudioPollAnswer } from '../lib/menu_studio_batch.js';
import { isPowerEnabled } from '../lib/power.js';
import { recordPollAnswer } from '../lib/quiz_engine.js';

export default async function (pollAnswer) {
  if (!await isPowerEnabled()) return;
  if (await recordStudioPollAnswer(pollAnswer)) return;
  await recordPollAnswer(pollAnswer);
}

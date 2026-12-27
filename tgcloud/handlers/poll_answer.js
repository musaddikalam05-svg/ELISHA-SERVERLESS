import { isPowerEnabled } from '../lib/power.js';
import { recordPollAnswer } from '../lib/quiz_engine.js';

export default async function (pollAnswer) {
  if (!await isPowerEnabled()) return;
  await recordPollAnswer(pollAnswer);
}

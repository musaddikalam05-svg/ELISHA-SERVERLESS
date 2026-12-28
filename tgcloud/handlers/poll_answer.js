import { protectUpdate } from '../lib/runtime_ready.js';
import { recordStudioPollAnswer } from '../lib/menu_studio_batch.js';
import { isPowerEnabled } from '../lib/power.js';
import { recordPollAnswer } from '../lib/quiz_engine.js';

async function handleUpdate (pollAnswer) {
  if (!await isPowerEnabled()) return;
  if (!pollAnswer.poll_id || !Array.isArray(pollAnswer.option_ids) || !pollAnswer.user?.id) return;
  if (await recordStudioPollAnswer(pollAnswer)) return;
  await recordPollAnswer(pollAnswer);
}

export default protectUpdate('poll_answer', handleUpdate);

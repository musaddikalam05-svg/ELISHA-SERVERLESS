import { recordPollAnswer } from '../lib/quiz_engine.js';

export default async function (pollAnswer) {
  await recordPollAnswer(pollAnswer);
}

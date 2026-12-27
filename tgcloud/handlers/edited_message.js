import { checkGroupMessageGuards } from '../lib/moderation.js';

export default async function (msg) {
  if (['group', 'supergroup'].includes(msg?.chat?.type)) {
    await checkGroupMessageGuards(msg, true);
  }
}

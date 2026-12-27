import { isPowerEnabled } from '../lib/power.js';
import { handleJoinRequest } from '../lib/join_verify.js';

export default async function (req) {
  if (!await isPowerEnabled()) return;
  await handleJoinRequest(req);
}

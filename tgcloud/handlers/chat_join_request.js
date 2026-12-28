import { protectUpdate } from '../lib/runtime_ready.js';
import { isPowerEnabled } from '../lib/power.js';
import { handleJoinRequest } from '../lib/join_verify.js';

async function handleUpdate (req) {
  if (!await isPowerEnabled()) return;
  await handleJoinRequest(req);
}

export default protectUpdate('chat_join_request', handleUpdate);

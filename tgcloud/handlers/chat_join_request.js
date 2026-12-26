import { handleJoinRequest } from '../lib/join_verify.js';

export default async function (req) {
  await handleJoinRequest(req);
}

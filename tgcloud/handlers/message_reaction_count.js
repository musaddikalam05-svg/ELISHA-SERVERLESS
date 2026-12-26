import { forwardUpdate } from '../lib/forward.js';

export default async function (_payload, ctx) {
  await forwardUpdate(ctx);
}

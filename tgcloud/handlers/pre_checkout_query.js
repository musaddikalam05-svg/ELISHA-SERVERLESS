import { isPowerEnabled } from '../lib/power.js';
import { api } from '../lib/tg_api.js';

export default async function (pcq) {
  if (!await isPowerEnabled()) return;
  if (!pcq || !pcq.id) return;
  await api.answerPreCheckoutQuery({ pre_checkout_query_id: pcq.id, ok: true }).catch(() => {});
}

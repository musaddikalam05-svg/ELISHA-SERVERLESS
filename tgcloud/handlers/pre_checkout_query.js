import { api } from '../lib/tg_api.js';

export default async function (pcq) {
  if (!pcq || !pcq.id) return;
  await api.answerPreCheckoutQuery({ pre_checkout_query_id: pcq.id, ok: true }).catch(() => {});
}

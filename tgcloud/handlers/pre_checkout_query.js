import { isPowerEnabled } from '../lib/power.js';
import { protectUpdate } from '../lib/runtime_ready.js';
import { api } from '../lib/tg_api.js';
import { claimStarsCheckout } from '../lib/miniapp_stars.js';

async function declinePayment(query) {
  if (!query.id) return;
  await api.answerPreCheckoutQuery({
    pre_checkout_query_id: query.id, ok: false,
    error_message: 'This Stars invoice is unavailable. Reopen checkout to create a new invoice.',
  });
}

async function handleUpdate(query) {
  if (!query.id) return;
  if (!await isPowerEnabled() || !await claimStarsCheckout(query)) {
    await declinePayment(query);
    return;
  }
  await api.answerPreCheckoutQuery({ pre_checkout_query_id: query.id, ok: true });
}

export default protectUpdate('pre_checkout_query', handleUpdate, declinePayment);

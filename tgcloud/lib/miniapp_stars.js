import { api, db } from 'sdk';
import { nowSec } from './config.js';
import { paymentConfig } from './miniapp_payments.js';

const newInvoice = 'pass2:';
const invoiceAge = 1800;

export async function createStarsInvoice(uid, body) {
  const cfg = await paymentConfig();
  const target = String(body.target_id || '1m');
  const type = String(body.target_type || 'pass');
  const quarter = ['3m', 'quarterly'].includes(target);
  if (!cfg.stars_enabled || !['pass', 'practice_pass'].includes(type) ||
      !['1m', 'monthly', '3m', 'quarterly'].includes(target)) {
    return { ok: false, error: 'Stars checkout is unavailable for this item.' };
  }
  const title = quarter ? '90-Day NEET Pro Pass' : 'ELISHA Scholar Pass';
  const stars = Number(quarter ? cfg.pass_3m_stars ?? 90 : cfg.pass_price_stars);
  if (!Number.isSafeInteger(stars) || stars <= 0) return { ok: false, error: 'Stars checkout is unavailable.' };

  const payload = newInvoice + uid + ':' + Date.now().toString(36) + ':' + Math.random().toString(36).slice(2);
  await db.run('INSERT INTO miniapp_star_invoices (payload,user_id,stars,created_at) VALUES (:p,:u,:s,:t)',
    { ':p': payload, ':u': uid, ':s': stars, ':t': nowSec() });
  try {
    const invoice_url = await api.createInvoiceLink({
      title, description: `Unlock ${title} on ELISHA Academy Pro`, payload, currency: 'XTR',
      prices: [{ label: title, amount: stars }],
    });
    return { ok: true, invoice_url, stars, message: 'Invoice ready.' };
  } catch {
    await db.run('DELETE FROM miniapp_star_invoices WHERE payload=:p', { ':p': payload }).catch(() => {});
    return { ok: false, error: 'Stars invoice unavailable right now.' };
  }
}

export async function matchStarsPayment(payment, uid, requireRecent = true) {
  const payload = payment?.invoice_payload;
  if (!uid || payment?.currency !== 'XTR' || !Number.isSafeInteger(payment.total_amount) ||
      typeof payload !== 'string' || !payload.startsWith(newInvoice)) return null;
  const invoice = await db.get('SELECT user_id,stars,created_at,checkout_query_id,paid_at FROM miniapp_star_invoices WHERE payload=:p', { ':p': payload });
  if (!invoice || invoice.user_id !== uid || invoice.stars !== payment.total_amount ||
      (requireRecent && (invoice.paid_at != null || invoice.created_at < nowSec() - invoiceAge)) ||
      (!requireRecent && !invoice.checkout_query_id)) return null;
  return invoice;
}

export async function claimStarsCheckout(query) {
  if (!await matchStarsPayment(query, query.from?.id)) return false;
  const result = await db.run(`UPDATE miniapp_star_invoices SET checkout_query_id=:q
    WHERE payload=:p AND paid_at IS NULL AND (checkout_query_id IS NULL OR checkout_query_id=:q)`,
  { ':p': query.invoice_payload, ':q': query.id });
  return result.rowsAffected > 0;
}

export async function markStarsInvoicePaid(payload) {
  const result = await db.run('UPDATE miniapp_star_invoices SET paid_at=:t WHERE payload=:p AND paid_at IS NULL',
    { ':p': payload, ':t': nowSec() });
  return result.rowsAffected > 0;
}

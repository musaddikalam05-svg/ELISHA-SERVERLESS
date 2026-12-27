import { db, kv, api } from 'sdk';
import { eq } from 'sdk/db';
import { mockTests, miniappUsers } from '../schema.js';
import { getEnv, nowSec } from './config.js';
import { paymentQr, svgImage } from './miniapp_files.js';

const settingsKey = 'elisha:v24_autopay_cfg';
const ordersKey = 'elisha:v24_pay_orders';
const error = message => ({ ok: false, error: message });

export async function paymentConfig() {
  const raw = await kv.get(settingsKey) || {};
  // Only public checkout fields may be returned to a student.
  const defaults = { upi_id: 'musaddik31370-1@oksbi', upi_name: 'ELISHA Academy', upi_enabled: true,
    stars_enabled: true, pass_price_inr: 49, pass_price_stars: 35, pass_duration_days: 30, razorpay_enabled: false };
  for (const key of [...Object.keys(defaults),'razorpay_key_id','upi_qr_url','pass_3m_inr','pass_3m_stars']) {
    if (raw[key] != null) defaults[key] = raw[key];
  }
  return defaults;
}

function uri(cfg,amount,reference) {
  const fields = { pa: cfg.upi_id, pn: cfg.upi_name, am: amount.toFixed(2), cu: 'INR', tn: reference };
  return 'upi://pay?'+Object.entries(fields).map(([k,v]) => k+'='+encodeURIComponent(v)).join('&');
}

export async function checkout(input, oid) {
  const cfg = await paymentConfig();
  const type = String(input.target_type || 'pass'), id = String(input.target_id || '1m');
  let item;
  if (type === 'pass' || type === 'practice_pass') {
    const quarter = ['3m','quarterly'].includes(id);
    item = { title: quarter ? '90-Day NEET Pro Pass' : 'ELISHA Scholar Pass',
      price_inr: quarter ? cfg.pass_3m_inr ?? 129 : cfg.pass_price_inr,
      price_stars: quarter ? cfg.pass_3m_stars ?? 90 : cfg.pass_price_stars };
  } else if (type === 'test') {
    const t = await db.select().from(mockTests).where(eq(mockTests.id,id)).get();
    if (t) item = { title:t.title, price_inr:t.isFree ? 0 : cfg.pass_price_inr, price_stars:t.isFree ? 0 : cfg.pass_price_stars };
  } else {
    const items = await kv.get(type === 'avatar' ? 'elisha:miniapp_avatars' : 'elisha:store_items_v10');
    item = items?.find(it => String(it.id) === id);
  }
  if (!item || !(Number(item.price_inr) > 0)) return error('No payable item found.');
  const price_inr = Number(item.price_inr);
  const upi_link = uri(cfg,price_inr,oid || id);
  if (upi_link.length > 230) return error('Payment reference too long.');
  const qr_url = cfg.upi_enabled ? svgImage(paymentQr(upi_link)).data_url : '';
  return { ...cfg, price_inr, price_stars: Number(item.price_stars || 0), target_type:type, target_id:id,
    title:item.title || item.name, upi_link, upi_uri: upi_link, qr_url };
}

export async function paymentImage(uid, oid, query) {
  let link;
  if (oid) {
    const order = (await kv.get(ordersKey))?.find(o => o.order_id === oid && o.user_id === uid);
    if (!order) return error('Order not found.');
    const cfg = await paymentConfig();
    if (!cfg.upi_enabled) return error('UPI is disabled.');
    link = order.upi_link || uri(cfg, Number(order.amount_inr), oid);
  } else {
    const item = await checkout(query);
    if (item.error || !item.upi_enabled) return error(item.error || 'UPI is disabled.');
    link = item.upi_link;
  }
  return svgImage(paymentQr(link));
}

function same(a,b) {
  if (!a || typeof b !== 'string' || a.length !== b.length) return false;
  let mismatch = 0;
  for (let i=0; i<a.length; i++) mismatch |= a.charCodeAt(i)^b.charCodeAt(i);
  return mismatch === 0;
}

// These routes are separate from an ordinary payment submission. Never trust
// a client-supplied user, amount or status to select the beneficiary.
export async function confirmPayment(tap, params) {
  const cfg = await kv.get(settingsKey);
  const webhook = cfg?.upi_webhook_key || await getEnv('UPI_WEBHOOK_KEY');
  let approve = true;
  if (tap) {
    const { oid, act, sig, exp } = params;
    if (!oid || !['approve','reject'].includes(act) || !/^\d+$/.test(exp) || Number(exp) <= nowSec()) return error('Invalid or expired payment link.');
    const secret = await getEnv('PAYMENT_SIGNING_SECRET',webhook);
    if (!secret || !globalThis.crypto?.subtle || !globalThis.TextEncoder) return error('Signed payment links unavailable. Use Owner Payments.');
    const enc = new TextEncoder();
    const key = await crypto.subtle.importKey('raw',enc.encode(secret),{ name:'HMAC',hash:'SHA-256' },false,['sign']);
    const digest = await crypto.subtle.sign('HMAC',key,enc.encode([oid,act,exp].join('|')));
    const expected = Array.from(new Uint8Array(digest).slice(0,16),v => v.toString(16).padStart(2,'0')).join('');
    if (!same(expected,sig)) return error('Invalid payment signature.');
    approve = act === 'approve';
  } else if (!same(webhook,params.webhook_key)) return error('Invalid UPI webhook key.');
  const prev = await kv.get(ordersKey) || [];
  const text = `${params.raw_text || ''} ${params.sender_note || ''}`.toUpperCase();
  const amount = Number(params.amount_inr ?? text.match(/(?:₹|RS\.?|INR)\s*([\d.]+)/)?.[1]);
  const oid = tap ? params.oid : text.match(/\bEL[A-Z0-9]{6,24}\b/)?.[0];
  const matches = prev.filter(o => o.status === 'pending' && (tap || o.created_ts > nowSec()-1800) &&
    (oid ? o.order_id === oid : amount > 0 && Math.abs(o.amount_inr-amount) < 0.005));
  if (matches.length !== 1) return tap ? error('Pending order not found.') : { ok: true, matched: false, reason: 'No unique pending order.' };
  return settle(prev, matches[0], approve, amount);
}

// The caller must already have verified owner access.
export async function reviewPayment(oid, uid, approve) {
  const prev = await kv.get(ordersKey) || [];
  const match = prev.find(o => String(o.order_id) === String(oid));
  if (!match || (uid && Number(match.user_id) !== Number(uid)) || !['pending','submitted'].includes(match.status)) {
    return error('Pending order not found.');
  }
  const result = await settle(prev, match, approve);
  if (result.ok) {
    await api.sendMessage({ chat_id: match.user_id, text: approve ? 'Your payment was approved and access granted.' : 'Your payment could not be verified. Please contact support.' }).catch(() => {});
    return { ...result, status:result.action, orders:await kv.get(ordersKey) };
  }
  return result;
}

async function settle(prev, match, approve, amount) {
  const order = { ...match, status: approve ? 'approved' : 'rejected' };
  if (amount > 0 && Math.abs(order.amount_inr-amount) >= 0.005) return error('Order amount mismatch.');
  const next = prev.map(o => o === match ? order : o);
  if (!(await kv.compareAndSwap(ordersKey,prev,next)).ok) return error('Order changed. Retry.');
  try {
    if (approve && ['pass','practice_pass'].includes(order.target_type)) {
      await db.update(miniappUsers).set({ hasPass:true, updatedAt:nowSec() }).where(eq(miniappUsers.userId,order.user_id)).run();
    } else if (approve) {
      const libKey = `elisha:user_lib:${order.user_id}`;
      const items = await kv.get(libKey) || [];
      await kv.set(libKey,[...new Set([...items,order.target_id])]);
    }
  } catch {
    await kv.compareAndSwap(ordersKey,next,prev);
    return error('Payment could not be applied. Check order status.');
  }
  return { ok:true, matched:true, order_id:order.order_id, action:order.status, order };
}

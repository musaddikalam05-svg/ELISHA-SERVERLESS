import { isRuntimeReady } from '../lib/runtime_ready.js';
import { isPowerEnabled } from '../lib/power.js';
import { db, kv } from 'sdk';
import { api } from '../lib/tg_api.js';
import { and, eq } from 'sdk/db';
import { promoCampaigns, groups } from '../schema.js';
import { nowSec } from '../lib/config.js';

async function runCampaign(c, now) {
  const d = JSON.parse(c.dataJson);
  const text = String(d.text || d.message || '').trim();
  if (!text) throw new Error('Missing campaign text');
  const interval = Number(d.interval_sec || Number(d.interval_min || 60) * 60);
  if (!Number.isFinite(interval)) throw new Error('Invalid campaign interval');

  // The UI's empty target list means all approved groups. Keep explicit IDs
  // (including channels) separate from that fallback.
  const ids = Array.isArray(d.chat_ids) ? d.chat_ids : d.chat_id ? [d.chat_id] : [];
  const targets = ids.length ? ids : (await db.select().from(groups).where(eq(groups.isApproved, true)).all()).map(g => g.id);
  const unique = [...new Set(targets.map(Number).filter(id => Number.isSafeInteger(id) && id < 0))].sort((a, b) => a - b);
  if (!unique.length) return;
  const key = `elisha:promo:${c.id}:${c.nextRunTs}`;
  const progress = await kv.get(key) || {};
  if (progress.resumeAt > now) return;
  const remaining = unique.filter(id => !progress.lastId || id > progress.lastId);
  let count = 0;
  for (const id of remaining.slice(0, 10)) {
    try {
      await api.sendMessage({
        chat_id: id, text, parse_mode: 'HTML', disable_web_page_preview: true,
        ...(d.button ? { reply_markup: { inline_keyboard: [[d.button]] } } : {}),
      });
      progress.sent = (progress.sent || 0) + 1;
    } catch (error) {
      if (error?.code === 429) {
        progress.resumeAt = now + Number(error.parameters?.retry_after || 60);
        await kv.set(key, progress, { ttl: 86400 });
        return;
      }
      progress.failed = (progress.failed || 0) + 1;
    }
    progress.lastId = id;
    count++;
  }
  await kv.set(key, progress, { ttl: 86400 });
  if (count < remaining.length) return;
  d.last_sent = progress.sent || 0;
  d.last_failed = progress.failed || 0;
  if (d.last_sent) d.sent_rounds = Number(d.sent_rounds || 0) + 1;
  await db.update(promoCampaigns)
    .set({ dataJson: JSON.stringify(d), nextRunTs: now + Math.max(300, interval) })
    .where(and(eq(promoCampaigns.id, c.id), eq(promoCampaigns.dataJson, c.dataJson), eq(promoCampaigns.nextRunTs, c.nextRunTs)))
    .run();
}

export default async function () {
  if (!await isPowerEnabled() || !await isRuntimeReady()) return;
  const now = nowSec();
  const list = await db.select().from(promoCampaigns).where(eq(promoCampaigns.enabled, true)).all();
  const failed = [];
  for (const c of list) {
    if (c.nextRunTs <= 0 || c.nextRunTs > now) continue;
    if (!await kv.add(`elisha:promo_lock:${c.id}`, now, { ttl: 90 })) continue;
    try {
      await runCampaign(c, now);
    } catch {
      failed.push(c.id);
    }
  }
  if (failed.length) throw new Error(`Invalid or failed campaigns: ${failed.join(', ')}`);
}

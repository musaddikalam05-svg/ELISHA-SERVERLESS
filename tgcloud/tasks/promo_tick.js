import { db } from 'sdk';
import { api } from '../lib/tg_api.js';
import { eq } from 'sdk/db';
import { promoCampaigns } from '../schema.js';
import { nowSec } from '../lib/config.js';

export default async function () {
  const now = nowSec();
  const list = await db.select().from(promoCampaigns).where(eq(promoCampaigns.enabled, true)).all().catch(() => []);
  for (const c of list) {
    if (c.nextRunTs <= 0 || c.nextRunTs > now) continue;
    let d = {};
    try {
      d = JSON.parse(c.dataJson || '{}');
    } catch {
      continue;
    }
    const targets = Array.isArray(d.chat_ids) ? d.chat_ids : (d.chat_id ? [d.chat_id] : []);
    const text = String(d.text || d.message || '').trim();
    const intervalSec = Math.max(300, Number(d.interval_sec || (Number(d.interval_min || 60) * 60)));
    if (text && targets.length) {
      for (const cid of targets.slice(0, 10)) {
        await api.sendMessage({ chat_id: Number(cid), text, parse_mode: 'HTML', disable_web_page_preview: true }).catch(() => {});
      }
    }
    await db.update(promoCampaigns).set({ nextRunTs: now + intervalSec }).where(eq(promoCampaigns.id, c.id)).run().catch(() => {});
  }
}

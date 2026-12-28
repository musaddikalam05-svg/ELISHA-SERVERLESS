import { db } from 'sdk';

// Compiling these projections detects an absent or partially applied schema.
// The CLI applies schema.js before live traffic. Update handlers never run DDL.
const probe = `SELECT
  (SELECT 1 FROM kv_store WHERE 0) AS c1,
  (SELECT id FROM users WHERE 0) AS c2,
  (SELECT id FROM groups WHERE 0) AS c3,
  (SELECT chat_id FROM advanced_group_settings WHERE 0) AS c4,
  (SELECT group_id FROM group_ai_modes WHERE 0) AS c5,
  (SELECT 1 FROM group_ui_customizations WHERE 0) AS c6,
  (SELECT user_id FROM miniapp_users WHERE 0) AS c7,
  (SELECT bw_ai_detect FROM group_antispam_settings WHERE 0) AS c8,
  (SELECT autoclean_v82_2 FROM ban_word_settings WHERE 0) AS c9,
  (SELECT warning_count FROM group_warnings WHERE 0) AS c10,
  (SELECT locked_until FROM phase4_flood_state WHERE 0) AS c11,
  (SELECT message_id FROM phase4_flood_events WHERE 0) AS c12,
  (SELECT allowed FROM phase4_link_rules WHERE 0) AS c13,
  (SELECT dismiss_until FROM phase4_bio_state WHERE 0) AS c14,
  (SELECT thread_id FROM phase4_bio_alerts WHERE 0) AS c15,
  (SELECT expires_at FROM phase4_smart_mutes WHERE 0) AS c16,
  (SELECT checkout_query_id FROM miniapp_star_invoices WHERE 0) AS c17`;

let pending;
let retryAt = 0;

export async function isRuntimeReady() {
  if (!pending) {
    if (Date.now() < retryAt) return false;
    pending = db.get(probe).then(() => true, () => {
      pending = undefined;
      retryAt = Date.now() + 5_000;
      console.warn('ELISHA SQLite is unavailable or migrations are pending. Check tgcloud migrate.');
      return false;
    });
  }
  return pending;
}

export function logRuntimeFailure(entry, error) {
  const kind = error?.name;
  console.warn(`ELISHA ${entry} failed (${['BotApiError', 'TaskError', 'KvError', 'CacheError', 'TypeError', 'RangeError'].includes(kind) ? kind : 'Error'}).`);
}

export function protectUpdate(entry, handler, onFailure, checkSchema = true) {
  return async (payload, ctx) => {
    try {
      if (!payload || typeof payload !== 'object') return;
      if (checkSchema && !await isRuntimeReady()) {
        if (onFailure) await onFailure(payload).catch(() => {});
        return;
      }
      await handler(payload, ctx);
    } catch (error) {
      logRuntimeFailure(entry, error);
      if (onFailure) await onFailure(payload).catch(() => {});
    }
  };
}

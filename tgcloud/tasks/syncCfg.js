import { isPowerEnabled } from '../lib/power.js';
import { getMainUrls } from '../lib/config.js';
import { syncAll4TierMenus } from '../lib/command_menus.js';
import { syncConfigFromMain } from '../lib/state.js';

export default async function () {
  if (!await isPowerEnabled()) return;
  if (getMainUrls().baseUrl) {
    const result = await syncConfigFromMain();
    if (!result.ok) throw new Error(result.reason || 'Configuration sync failed');
  }
  // Standalone mode keeps configuration in local KV. Refresh Telegram scopes
  // using the current owner list without touching custom group overrides.
  const report = await syncAll4TierMenus();
  if (report.some(line => line.startsWith('⚠'))) throw new Error(report.join('\n'));
  return report;
}

import { sendPrivateStartNotification } from '../lib/start_ui.js';
import { isPowerEnabled } from '../lib/power.js';
export default async function (input) {
  if (await isPowerEnabled()) await sendPrivateStartNotification(input);
}

import { syncConfigFromMain } from '../lib/state.js';

export default async function () {
  await syncConfigFromMain();
}

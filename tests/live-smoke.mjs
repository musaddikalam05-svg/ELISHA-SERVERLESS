import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { registerHooks } from 'node:module';
import { runInNewContext } from 'node:vm';
import { scanFiles, findStrayFiles } from '../node_modules/@tgcloud/cli/src/core/scanner.js';
import { findDisallowedModules } from '../node_modules/@tgcloud/cli/src/core/project-layout.js';
import { loadProjectConfig } from '../node_modules/@tgcloud/cli/src/core/project-config.js';
import { scanStatic } from '../node_modules/@tgcloud/cli/src/core/static.js';
import { createSqliteSdk } from './helpers/serverless-sqlite.mjs';

const { native, db, dsl, tables } = createSqliteSdk();
const callLog = [], taskLog = [], runtimeWarnings = [];
const originalWarn = console.warn;
console.warn = (...values) => runtimeWarnings.push(values.join(' '));
const originalNow = Date.now;
let clock = originalNow();
Date.now = () => clock;

const ownerId = 8949872235, memberId = 515151, adminId = 171717, botId = 700001;
const owner = { id: ownerId, first_name: 'Owner', is_bot: false };
const student = { id: memberId, first_name: 'Student', is_bot: false };
const group = { id: -1001005550001, type: 'supergroup', title: 'Smoke test forum', is_forum: true };
const ownerChat = { id: ownerId, type: 'private', first_name: 'Owner' };
const memberships = new Map([[adminId, 'administrator'], [botId, 'administrator']]);
let sequence = 100, rejectDeletion = false, invoicePayload;
const api = new Proxy({}, {
  get(_, method) {
    return async params => {
      callLog.push({ method, params });
      if (method === 'getMe') return { id: botId, username: 'Elisha_m_bot', is_bot: true };
      if (method === 'getChatMember') {
        const status = memberships.get(params.user_id) || 'member';
        return { status, user: { id: params.user_id, first_name: 'Live user' },
          can_restrict_members: status === 'administrator', can_change_info: status === 'administrator' };
      }
      if (method === 'getChat') return { ...group, id: params.chat_id };
      if (method === 'getChatAdministrators') return [];
      if (method === 'getUserProfilePhotos') return { total_count: 0, photos: [] };
      if (method === 'sendMessage' || method === 'sendPhoto') return { message_id: ++sequence, chat: { id: params.chat_id } };
      if (method === 'createInvoiceLink') { invoicePayload = params.payload; return 'https://t.me/invoice/test'; }
      if (method === 'deleteMessage' && rejectDeletion) throw new Error('simulated permission failure');
      return true;
    };
  },
});
const keys = new Map();
const kv = {
  async get(key) { return structuredClone(keys.get(key) ?? null); },
  async set(key, value) { keys.set(key, structuredClone(value)); },
  async delete(key) { keys.delete(key); },
  async add(key, value) {
    if (keys.has(key)) return false;
    keys.set(key, structuredClone(value));
    return true;
  },
  async incr(key, value) {
    const total = (keys.get(key) || 0) + value;
    keys.set(key, total);
    return total;
  },
  async compareAndSwap(key, expected, value) {
    const current = keys.get(key) ?? null;
    if (JSON.stringify(current) !== JSON.stringify(expected)) return { ok: false, value: current };
    keys.set(key, structuredClone(value));
    return { ok: true, value };
  },
};
globalThis.liveSmoke = {
  dsl, sdk: { db, api, kv, cache: kv, tasks: { async enqueue(...args) { taskLog.push(args); } },
    async fetch() { throw new Error('Unexpected outbound HTTP in live smoke'); } },
};
registerHooks({
  resolve(specifier, ctx, next) {
    if (specifier === 'sdk/db') return {
      url: 'data:text/javascript,export const { table,integer,text,real,boolean,json,index,uniqueIndex,primaryKey,sql,eq,and,asc,desc,lt,gt } = globalThis.liveSmoke.dsl;',
      shortCircuit: true,
    };
    if (specifier === 'sdk') return { url: 'data:text/javascript,export const {db,api,kv,cache,tasks,fetch}=globalThis.liveSmoke.sdk;export class EndpointError extends Error{constructor(message,parameters){super(message);this.parameters=parameters;}}export class InputFile{constructor(bytes,name){this.bytes=bytes;this.name=name;}}', shortCircuit: true };
    return next(specifier, ctx);
  },
});

const load = path => import(new URL('../tgcloud/' + path + '.js', import.meta.url));
const modules = new Map();
const calls = method => callLog.filter(call => call.method === method).map(call => call.params);
const quiet = () => assert.deepEqual(runtimeWarnings, []);
const message = fields => ({ message_id: ++sequence, date: Math.floor(clock / 1000), chat: group, from: student, ...fields });
const click = (data, extra = {}) => ({ id: String(++sequence), from: owner, chat_instance: '5312', data, message: message({ chat: ownerChat, from: { id: botId, is_bot: true } }), ...extra });
function update(kind, payload) {
  return modules.get('handlers/' + kind + '.js')(payload, { update: { update_id: ++sequence, [kind]: payload } });
}
const endpointContext = { initData: { user: student } };
let passed = 0;
async function verify(name, test) {
  callLog.length = 0;
  runtimeWarnings.length = 0;
  await test();
  passed++;
  console.log('PASS ' + name);
}

await verify('CLI manifest names, schedules and Mini App static assets', async () => {
  const config = loadProjectConfig();
  const manifest = scanFiles();
  assert.deepEqual(findStrayFiles(), []);
  assert.deepEqual(findDisallowedModules(manifest), []);
  assert(manifest.includes('schema.js'));
  const { manifest: assets, nonNfc } = scanStatic(config.static.source);
  assert.deepEqual(nonNfc, []);
  const index = readFileSync('miniapp/index.html', 'utf8');
  for (const [, path] of index.matchAll(/(?:src|href)="((?:\.\/)?[\w.-]+\.(?:js|css|json))"/g)) assert(assets[path.replace(/^\.\//, '')], path);
  for (const { task } of Object.values(config.schedules)) assert(manifest.includes(`tasks/${task}.js`));
  // Loading the routes before schema.js simulates initial isolates between push and migrate.
  for (const path of manifest.filter(path => path !== 'schema.js')) {
    const loaded = await import(new URL('../tgcloud/' + path, import.meta.url));
    if (/^(handlers|endpoints|tasks)\//.test(path)) {
      assert.equal(typeof loaded.default, 'function', path);
      modules.set(path, loaded.default);
    }
  }
  assert(tables.length >= 150, 'Schema module declares all runtime tables');
  console.log(`Checked ${manifest.length} deploy modules, ${Object.keys(assets).length} static assets and ${Object.keys(config.schedules).length} schedule targets`);
});

const endpoint = (input, ctx = endpointContext) => modules.get('endpoints/api.js')(input, ctx);
await verify('Traffic during pending migration stops cleanly and retries after schema repair', async () => {
  native.exec('ALTER TABLE phase4_bio_alerts RENAME TO phase4_bio_alerts_pending');
  await update('message', message({ text: 'Before migration' }));
  await assert.rejects(endpoint({ route: '/api/bootstrap' }), error => error.parameters?.code === 'SERVICE_NOT_READY');
  assert.equal(calls('sendMessage').length, 0);
  assert.equal(runtimeWarnings.length, 1);
  native.exec('ALTER TABLE phase4_bio_alerts_pending RENAME TO phase4_bio_alerts');
  clock += 5001;
  assert((await endpoint({ route: '/api/status' })).ok);
});

await verify('Fresh SQLite boot with empty question bank and verified Mini App identity', async () => {
  await assert.rejects(endpoint({ route: '/api/bootstrap' }, {}), error => error.parameters?.code === 'UNAUTHORIZED');
  const result = await endpoint({ route: '/api/bootstrap' });
  assert(result.ok);
  assert.equal(result.user.id, memberId);
  assert.equal(result.is_owner, false);
  assert(native.prepare('SELECT 1 FROM miniapp_users WHERE user_id=?').get(memberId));
  const ownerBoot = await endpoint({ route: '/api/bootstrap' }, { initData: { user: owner } });
  assert.equal(ownerBoot.is_owner, true);
  quiet();
});

await verify('Group message and anonymous admin, sender-chat service post, and edit shapes', async () => {
  await update('message', message({ text: 'Hello class' }));
  assert(native.prepare('SELECT 1 FROM users WHERE id=?').get(memberId));
  assert(native.prepare('SELECT 1 FROM groups WHERE id=?').get(group.id));
  const anonymous = message({ from: { id: 1087968824, is_bot: true, first_name: 'Group' }, sender_chat: group,
    text: 'Anonymous admin post', is_topic_message: true, message_thread_id: 9 });
  await update('message', anonymous);
  await update('message', message({ from: undefined, sender_chat: { id: -100133, type: 'channel' }, is_automatic_forward: true, text: 'Linked announcement' }));
  await update('edited_message', anonymous);
  await update('channel_post', { message_id: 1, date: anonymous.date, chat: { id: -100133, type: 'channel' }, text: 'Channel post' });
  assert.equal(calls('deleteMessage').length, 0);
  quiet();
});

await verify('Settings callback, inline callbacks, inaccessible messages, and unknown command no-op', async () => {
  await update('callback_query', click(`settings_antispam:${group.id}`));
  assert.match(calls('editMessageText').at(-1).text, /Anti-Spam/);
  await update('callback_query', click('qnotif:later:action', { message: undefined, inline_message_id: 'inline01' }));
  await update('callback_query', click(`settings_antispam:${group.id}`, { message: { chat: group, message_id: 18, date: 0 } }));
  await update('callback_query', click('nminl:nextmcq', { message: undefined, inline_message_id: 'inline02' }));
  assert.match(calls('answerCallbackQuery').at(-1).text, /No more questions/);
  const outbound = calls('sendMessage').length;
  await update('message', message({ text: '/unported_smoke_command' }));
  await update('message', message({ text: '/warn@SomeOtherBot' }));
  assert.equal(calls('sendMessage').length, outbound);
  quiet();
});

await verify('All native update entry points accept missing payloads and empty optional fields', async () => {
  for (const name of modules.keys()) {
    if (!name.startsWith('handlers/')) continue;
    const kind = name.slice(9, -3);
    await update(kind, null);
    await update(kind, {});
  }
  await update('inline_query', { id: 'iq1', from: student, offset: '', query: '' });
  assert(calls('answerInlineQuery').at(-1).results.length > 0);
  quiet();
});

await verify('Telegram errors stop the affected update without leaking an error into the group', async () => {
  const { setGroupSetting } = await load('lib/config');
  await setGroupSetting(group.id, 'block_channel_posts', '1');
  rejectDeletion = true;
  await update('message', message({ from: undefined, sender_chat: { id: -100133, type: 'channel' }, text: 'Blocked channel post' }));
  rejectDeletion = false;
  assert.equal(calls('sendMessage').length, 0);
  assert.equal(runtimeWarnings.length, 1);
  assert(!runtimeWarnings[0].includes('simulated permission failure'));
  await setGroupSetting(group.id, 'block_channel_posts', '0');
});

await verify('Stars checkout and payment updates use server pricing, approved invoice, and one grant', async () => {
  const result = await endpoint({ route: '/api/payments/stars_invoice', method: 'POST', body: { target_id: '1m' } });
  assert(result.ok);
  assert.equal(calls('createInvoiceLink')[0].prices[0].amount, 35);
  const checkout = { id: 'pcq1', from: student, invoice_payload: invoicePayload, currency: 'XTR', total_amount: 35 };
  await update('pre_checkout_query', { ...checkout, from: owner });
  assert.equal(calls('answerPreCheckoutQuery').at(-1).ok, false);
  await update('pre_checkout_query', checkout);
  assert.equal(calls('answerPreCheckoutQuery').at(-1).ok, true);
  const paid = message({ chat: { id: student.id, type: 'private' }, successful_payment: {
    invoice_payload: invoicePayload, currency: 'XTR', total_amount: 35, telegram_payment_charge_id: 'charge-smoke',
  } });
  await update('message', paid);
  await update('message', paid);
  assert.equal(native.prepare('SELECT has_pass FROM miniapp_users WHERE user_id=?').get(student.id).has_pass, 1);
  assert.equal(calls('sendMessage').filter(params => params.chat_id === student.id).length, 1);
  quiet();
});

await verify('Scheduled tasks complete on a fresh configuration', async () => {
  await modules.get('tasks/scheduler_tick.js')({});
  await modules.get('tasks/promo_tick.js')({});
  assert.equal(native.prepare('SELECT autoclean_v82_2 FROM ban_word_settings WHERE id=1').get().autoclean_v82_2, 1);
  quiet();
});

await verify('Mini App bridge builds a signed SDK call and reports unavailable sessions', async () => {
  const code = readFileSync('miniapp/index.html', 'utf8').match(/<script>([\s\S]+?)<\/script>/)[1];
  const calls = [];
  const window = { location: { origin: 'https://app.example' }, fetch: async url => {
    assert.equal(url, './vault_catalog.json');
    return new Response('[]');
  } };
  const document = { addEventListener() {} };
  runInNewContext(code, { window, document, Response, Request, URL, FormData, setTimeout, clearTimeout });
  assert.equal((await window.fetch('/api/bootstrap')).status, 503);
  window.Telegram = { WebApp: { Serverless: { call(name, payload, done) {
    calls.push([name, payload]);
    done(null, { ok: true, user: { id: 1 } });
  } } } };
  const result = await window.fetch(new Request('https://app.example/api/bootstrap?v=1', {
    method: 'POST', body: JSON.stringify({ session: 2 }),
  }));
  assert.equal((await result.json()).user.id, 1);
  assert.deepEqual(JSON.parse(JSON.stringify(calls)), [['api', { route: '/api/bootstrap', method: 'POST', query: { v: '1' }, body: { session: 2 } }]]);
  assert.deepEqual(await (await window.fetch('/api/v56/vault/catalog')).json(), []);
});

Date.now = originalNow;
console.warn = originalWarn;
console.log(`Live smoke passed ${passed} groups`);

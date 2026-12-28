import assert from 'node:assert/strict';
import {registerHooks} from 'node:module';
import {pathToFileURL} from 'node:url';
import { deflateSync } from 'node:zlib';
import {DatabaseSync} from 'node:sqlite';
const native = new DatabaseSync(':memory:');
const tables=[];
const valueSql=v=>v && typeof v==='object' && v.sql!==undefined?v.sql:v===null?'NULL':typeof v==='boolean'?String(Number(v)):typeof v==='number'?String(v):"'"+String(v).replaceAll("'","''")+"'";
const column=(type,name)=>({name,type,flags:{},notNull(){this.flags.notnull=true;return this;},primaryKey(opts){this.flags.pk=true;this.flags.auto=!!opts?.autoIncrement;return this;},unique(){this.flags.unique=true;return this;},constraint(v){this.flags.constraint=v;return this;},default(v){this.flags.default=v;return this;}});
const dsl={
 integer:n=>column('INTEGER',n),text:n=>column('TEXT',n),real:n=>column('REAL',n),boolean:n=>column('INTEGER',n),json:n=>column('TEXT',n),
 sql:(strings,...values)=>({sql:strings.reduce((s,x,i)=>s+(i?valueSql(values[i-1]):'')+x,'')}),
 primaryKey:({columns})=>({pk:columns}),
 index:name=>({on:(...columns)=>({name,columns})}),
 uniqueIndex:name=>({on:(...columns)=>({name,columns,unique:true})}),
 desc:c=>c,asc:c=>c,lt:(c,v)=>({c,v}),eq:(c,v)=>({c,v}),and:(...preds)=>preds
};
dsl.table=(name,cols,build)=>{
 const constraints=build?build(cols):[];
 const list=Array.isArray(constraints)?constraints:Object.values(constraints);
 const columns=Object.values(cols).map(c=>'"'+c.name+'" '+c.type+(c.flags.pk?' PRIMARY KEY'+(c.flags.auto?' AUTOINCREMENT':''):'')+(c.flags.notnull?' NOT NULL':'')+(c.flags.unique?' UNIQUE':'')+(Object.hasOwn(c.flags,'default')?' DEFAULT '+valueSql(c.flags.default):''));
 for(const c of list)if(c.pk)columns.push('PRIMARY KEY('+c.pk.map(x=>'"'+x.name+'"').join(',')+')');
 native.exec('CREATE TABLE "'+name+'" ('+columns.join(',')+')');
 for(const idx of list)if(idx.columns)native.exec('CREATE '+(idx.unique?'UNIQUE ':'')+'INDEX "'+idx.name+'" ON "'+name+'" ('+idx.columns.map(c=>'"'+c.name+'"').join(',')+')');
 tables.push({name,cols});
 return {tableName:name,...cols};
};
const clean=bindings=>Object.fromEntries(Object.entries(bindings || {}).map(([k,v])=>[k.replace(/^:/,''),typeof v === 'boolean' ? Number(v) : v]));
const db={
 async all(query,bindings){return native.prepare(query).all(clean(bindings));},
 async get(query,bindings){return native.prepare(query).get(clean(bindings)) || null;},
 async run(query,bindings){const s=native.prepare(query);if(/RETURNING/i.test(query)){const rows=s.all(clean(bindings));return {rows,rowsAffected:rows.length};}const result=s.run(clean(bindings));return {rows:[],rowsAffected:result.changes};},
 select(){let table,pred;const run=()=>{
  const items=pred?(Array.isArray(pred)?pred.flat(Infinity):[pred]):[];
  const fields=Object.entries(table).filter(([k,c])=>k!=='tableName'&&c?.name).map(([key,c])=>'"'+c.name+'" AS "'+key+'"').join(',');
  const sql='SELECT '+fields+' FROM '+table.tableName+(items.length?' WHERE '+items.map((p,i)=>'"'+p.c.name+'"=:v'+i).join(' AND '):'');
  const bind=Object.fromEntries(items.map((p,i)=>[':v'+i,p.v]));return db.all(sql,bind);
 };return {from(t){table=t;return this},where(p){pred=p;return this},async get(){return (await run())[0]||null;},async all(){return run();}};}

 ,insert(table){let data,conflict;return {
  values(value){data=value;return this},onConflictDoUpdate(value){conflict=value;return this},
  async run(){
   const entries=Object.entries(data),params=Object.fromEntries(entries.map(([key,value],i)=>[':v'+i,value]));
   const columns=entries.map(([key])=>'"'+table[key].name+'"').join(','),values=entries.map((_,i)=>':v'+i).join(',');
   let sql='INSERT INTO '+table.tableName+' ('+columns+') VALUES ('+values+')';
   if(conflict){const target=(Array.isArray(conflict.target)?conflict.target:[conflict.target]).map(c=>'"'+c.name+'"').join(',');const sets=Object.entries(conflict.set).map(([key,value],i)=>{params[':s'+i]=value;return '"'+table[key].name+'"=:s'+i});sql+=' ON CONFLICT('+target+') DO UPDATE SET '+sets.join(',');}
   return db.run(sql,params);
  }
 };}
};
const values=new Map(),apiCalls=[];
const kv={async get(k){return structuredClone(values.get(k)??null)},async set(k,v){values.set(k,structuredClone(v));},async add(k,v){if(values.has(k))return false;values.set(k,v);return true;},async delete(k){values.delete(k);}};
const memberships=new Map();
let nextId = 7000, bio = '', files = new Map();
const role = (chatId, id) => memberships.get(`${chatId}:${id}`) || { user: { id, first_name: id === 700 ? 'Elisha' : 'Ana' }, status: 'member' };
const api = new Proxy({}, { get: (_, method) => async params => {
  apiCalls.push({ method, params });
  if (method === 'getMe') return { id: 700, username: 'Elisha_m_bot' };
  if (method === 'getChatMember') return role(params.chat_id, params.user_id);
  if (method === 'getChat') return { id: params.chat_id, type: 'supergroup', permissions: { can_send_messages: true, can_send_photos: false } };
  if (method === 'getChatAdministrators') return [];
  if (method === 'getFileContent') return files.get(params);
  if (method === 'sendMessage') return { message_id: nextId++, chat: { id: params.chat_id } };
  return true;
}});
const fetch = async (_url, init) => {
  const request = JSON.parse(init.body);
  if (request.action === 'resolve_entity') return { json: async () => ({ ok: true, id: 515151, first_name: 'Ana', bio }) };
  return { ok: false };
};
globalThis.phase4 = { dsl, sdk: { db, kv, api, fetch, cache: kv, tasks: { async enqueue(...args) { apiCalls.push({ method: 'enqueue', params: args }); } } } };
registerHooks({resolve(s,c,n){
 if(s==='sdk/db')return {url:'data:text/javascript,export const {table,integer,text,real,boolean,json,index,uniqueIndex,primaryKey,sql,eq,and,desc,asc,lt}=globalThis.phase4.dsl',shortCircuit:true};
 if(s==='sdk')return {url:'data:text/javascript,export const {db,kv,api,tasks,fetch,cache}=globalThis.phase4.sdk;export class EndpointError extends Error{};export class InputFile{constructor(bytes,name){this.bytes=bytes;this.name=name;}}',shortCircuit:true};
 return n(s,c);
}});
const entry=s=>pathToFileURL(process.cwd()+'/tgcloud/'+s+'.js');
globalThis.phase4.sdk.cache=kv;
kv.compareAndSwap = async (key, expected, value) => {
  const current = values.get(key) ?? null;
  if (JSON.stringify(current) !== JSON.stringify(expected)) return { ok: false, value: structuredClone(current) };
  values.set(key, structuredClone(value));
  return { ok: true, value: structuredClone(value) };
};

await import(entry('schema'));
const callback = (await import(entry('handlers/callback_query'))).default;
const message = (await import(entry('handlers/message'))).default;
const { setEnvMap, setGroupSetting } = await import(entry('lib/config'));
const { antispamSettings, handleAntispamMessage, handleFloodInput } = await import(entry('lib/phase4/antispam_controls'));
const { cleanFirstName, enforceFlood, isCrashUnicodeSpam } = await import(entry('lib/phase4/antispam_flood_pro'));
const { getLinkTypeRules, classifyUrl, extractLinks, checkLinks } = await import(entry('lib/phase4/link_type_rules'));
const { handleBioMessage } = await import(entry('lib/phase4/bio_link_detector'));
const { handleBanWordsMessage, runBanListAutoclean } = await import(entry('lib/phase4/ban_words'));
const { handleWarningCommand, enforceWarningMute } = await import(entry('lib/phase4/warnings'));
const { moderate, shieldedMemberAction } = await import(entry('lib/phase4/moderation_shield'));
const { smartAutoDelete } = await import(entry('lib/phase4/smart_moderation'));
const { pngLuma } = await import(entry('lib/phase4/qr_png'));
const gid = -1001234, owner = 8949872235, admin = 313131, student = 515151;
const group = { id: gid, title: 'Study room', username: 'studyroom', type: 'supergroup' };
const actor = id => ({ id, first_name: id === owner ? 'Owner' : id === admin ? 'Admin' : 'Ana', last_name: 'Hidden' });
const msg = (text, extra = {}) => ({ chat: group, message_id: 7, from: actor(student), text, is_topic_message: true, message_thread_id: 19, ...extra });
const dm = (text, id = owner) => ({ text, from: actor(id), message_id: 3, chat: { id, type: 'private' } });
const click = (data, id = owner, chat = dm('').chat) => callback({ id: 'c', data, from: actor(id), message: {
  chat, message_id: 3, text: 'Alert', is_topic_message: chat.id === gid, message_thread_id: chat.id === gid ? 19 : undefined,
} });
const calls = method => apiCalls.filter(call => call.method === method).map(call => call.params);
const last = method => calls(method).at(-1);
const membership = (uid, status, props = {}) => memberships.set(`${gid}:${uid}`, { user: actor(uid), status, ...props });
membership(700, 'administrator', { can_change_info: true, can_restrict_members: true });
membership(admin, 'administrator', { can_change_info: true, can_restrict_members: true });

let passed = 0;
async function verify(name, run) {
  apiCalls.length = 0;
  await run();
  passed++;
  console.log('PASS ' + name);
}

await verify('Settings handoff and Python guard layouts, toggle lock, punishment and duration cycles', async () => {
  await click(`settings_antispam:${gid}`);
  assert.equal(last('editMessageText').reply_markup.inline_keyboard[0][0].text, '🚫 Banned Words · 🔴 OFF · 0');
  await click(`qr_settings:${gid}:toggle`);
  assert.equal((await antispamSettings(gid)).qr_enabled, 1);
  assert.deepEqual(last('editMessageText').reply_markup.inline_keyboard.map(row => row.length), [2, 2]);
  await click(`qr_settings:${gid}:punish`, admin);
  assert.match(last('answerCallbackQuery').text, /Locked/);
  assert.equal((await antispamSettings(gid)).qr_punishment, 'mute');
  await click(`qr_settings:${gid}:punish`);
  assert.equal((await antispamSettings(gid)).qr_punishment, 'ban');
  await click(`bw_settings:${gid}:toggle`);
  await click(`bw_settings:${gid}:dur`);
  assert.equal((await antispamSettings(gid)).bw_mute_minutes, 60);
  assert.equal(last('answerCallbackQuery').text, 'Mute Duration: 1h');
});

await verify('Flood settings ForceReply captures valid and invalid owner input in SQLite', async () => {
  await click(`flood_settings:${gid}:toggle`);
  await click(`flood_settings:${gid}:limit`);
  assert.deepEqual(last('sendMessage').reply_markup, { force_reply: true, selective: true });
  assert(await handleFloodInput(dm('101')));
  assert.match(last('sendMessage').text, /between 2 and 100/);
  await message(dm('6'));
  const cfg = await antispamSettings(gid);
  assert.equal(cfg.flood_limit, 6);
  assert.equal(cfg.flood_enabled, 1);
  await message(dm('/setfloodlimit 99'));
  assert.equal((await antispamSettings(gid)).flood_limit, 99);
});

await verify('Flood counters dedupe album events, sweep all IDs, store lockout and alert once', async () => {
  const cfg = { flood_limit: 5, flood_punishment: 'delete' };
  let punishments = 0;
  const punish = async () => { punishments++; return { ok: true, line: '🗑️ <b>Action:</b> Message removed.' }; };
  assert.equal(await enforceFlood(msg('album', { message_id: 10, media_group_id: 'album' }), cfg, punish, 50), false);
  assert.equal(await enforceFlood(msg('album', { message_id: 11, media_group_id: 'album' }), cfg, punish, 50.1), false);
  assert.equal(await enforceFlood(msg('two', { message_id: 12 }), cfg, punish, 50.2), false);
  assert.equal(await enforceFlood(msg('three', { message_id: 13 }), cfg, punish, 50.3), false);
  assert.equal(await enforceFlood(msg('four', { message_id: 14 }), cfg, punish, 50.4), true);
  assert.deepEqual(last('deleteMessages').message_ids, [10, 11, 12, 13, 14]);
  assert.deepEqual(last('sendMessage').reply_markup.inline_keyboard.map(row => row.map(btn => btn.callback_data)), [
    [`fldact:kick:${gid}:${student}`, `fldact:ban:${gid}:${student}`], [`fldact:unmute:${gid}:${student}`],
  ]);
  assert.match(last('sendMessage').text, /Purged:<\/b> 5/);
  assert(!last('sendMessage').text.includes('Hidden'));
  assert(await enforceFlood(msg('silent', { message_id: 15 }), cfg, punish, 51));
  assert.equal(punishments, 1);
  assert.equal(calls('sendMessage').length, 1);
  assert.equal(native.prepare('SELECT locked_until FROM phase4_flood_state').get().locked_until, 70.4);
  assert(isCrashUnicodeSpam('𒐫'.repeat(12)));
  assert.equal(cleanFirstName({ first_name: '𒐫 A\u200b B', last_name: 'Hidden' }), 'A B');
});

await verify('Link type extraction, hidden links, Telegram exceptions, SQLite scopes and presets', async () => {
  assert.deepEqual(extractLinks('🙂 x.com and mail@example.net', [
    { type: 'url', offset: 3, length: 5 }, { type: 'text_link', offset: 0, length: 2, url: 'https://youtu.be/test' },
  ]), ['x.com', 'https://youtu.be/test']);
  assert.equal(classifyUrl('t.me/c/1234/19/7', { chatId: gid }), 'same_group');
  assert.equal(classifyUrl('https://sub.elishaacademy.dpdns.org'), 'elisha_bot');
  assert.equal(classifyUrl('https://t.me/other?start=abc'), 'telegram_bot');
  assert.equal(classifyUrl('https://goo.gl/maps/x'), 'google_drive');
  assert.equal((await checkLinks(group, 'example.com and https://stake.com/', [])).category, 'scam_betting');
  await click(`ltr:open:bio:${gid}`);
  assert.equal(last('editMessageText').reply_markup.inline_keyboard.length, 13);
  await click(`ltr:pre:chat:${gid}:study_safe`);
  assert.equal((await getLinkTypeRules(gid, 'chat')).youtube, true);
  assert.equal((await getLinkTypeRules(gid, 'bio')).youtube, false);
  await click(`ltr:tog:chat:${gid}:youtube`);
  assert.equal(native.prepare('SELECT allowed FROM phase4_link_rules WHERE scope=\'chat\' AND category=\'youtube\'').get().allowed, 0);
});

await verify('Live link guard deletes, applies configured punishment and posts exact topic controls', async () => {
  await click(`link_settings:${gid}:toggle`);
  await click(`link_settings:${gid}:scam`);
  assert(await handleAntispamMessage(msg('Visit https://stake.com/', { message_id: 20 })));
  assert.equal(last('deleteMessage').message_id, 20);
  assert.equal(last('banChatMember').user_id, student);
  assert.equal(last('sendMessage').message_thread_id, 19);
  assert.deepEqual(last('sendMessage').reply_markup.inline_keyboard.map(row => row.length), [2, 1]);
  assert.match(last('sendMessage').text, /Scam Link Blocked/);
  await moderate(gid, student, 'unban');
});

function finderPng() {
  const width = 105;
  const raw = Buffer.alloc((width + 1) * width, 255);
  for (let y = 0; y < width; y++) raw[y * (width + 1)] = 0;
  for (const [x0, y0] of [[3, 3], [63, 3], [3, 63]]) {
    for (let y = 0; y < 35; y++) for (let x = 0; x < 35; x++) {
      const distance = Math.max(Math.abs(Math.floor(x / 5) - 3), Math.abs(Math.floor(y / 5) - 3));
      raw[(y0 + y) * (width + 1) + x0 + x + 1] = distance === 2 ? 255 : 0;
    }
  }
  const chunk = (type, data) => {
    const size = Buffer.alloc(4);
    size.writeUInt32BE(data.length);
    return Buffer.concat([size, Buffer.from(type), data, Buffer.alloc(4)]);
  };
  const header = Buffer.alloc(13);
  header.writeUInt32BE(width, 0);
  header.writeUInt32BE(width, 4);
  header[8] = 8;
  return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk('IHDR', header), chunk('IDAT', deflateSync(raw)), chunk('IEND', Buffer.alloc(0))]);
}

await verify('QR image document decoding and moderation action row shape', async () => {
  const bytes = finderPng();
  assert.equal(pngLuma(bytes).width, 105);
  files.set('qr-document', bytes);
  const media = { file_id: 'qr-document', file_unique_id: 'qr-document', mime_type: 'image/png', file_size: bytes.length };
  assert(await handleAntispamMessage(msg('', { document: media, message_id: 21 })));
  assert.match(last('sendMessage').text, /QR Code Blocker Triggered/);
  assert.deepEqual(last('sendMessage').reply_markup.inline_keyboard.map(row => row.map(button => button.style)), [['danger', 'danger'], ['success']]);
  await moderate(gid, student, 'unban');
});

await verify('Owner global ban list, normalized manual matching, review persistence and admin-only popup', async () => {
  await message(dm('/addban\nspammer, Spammer, otherword'));
  assert.equal(native.prepare('SELECT count(*) AS n FROM banned_words WHERE chat_id=0').get().n, 2);
  await message(dm('/setbanmute 2h'));
  assert.equal(native.prepare('SELECT mute_seconds FROM ban_word_settings WHERE id=1').get().mute_seconds, 7200);
  assert.equal(await handleBanWordsMessage(msg('notspammer')), false);
  assert.equal(await handleBanWordsMessage(msg('spammer https://example.com')), false);
  assert(await handleBanWordsMessage(msg('s.p.@.m.m.e.r', { message_id: 24 })));
  const review = native.prepare('SELECT * FROM ban_word_reviews WHERE chat_id=?').get(gid);
  assert.equal(review.source_text, 's.p.@.m.m.e.r');
  assert.equal(last('sendMessage').reply_markup.inline_keyboard[0][0].callback_data, 'bwreview:' + review.id);
  await click('bwreview:' + review.id, student, group);
  assert.match(last('answerCallbackQuery').text, /Only group admins/);
  await click('bwreview:' + review.id, admin, group);
  assert.match(last('answerCallbackQuery').text, /^📝 Message:/);
  await click(`bw:unmute:${gid}:${student}`, admin, group);
  assert.equal(native.prepare('SELECT count(*) AS n FROM ban_word_mutes').get().n, 0);
  assert(calls('sendMessage').some(params => params.chat_id === owner && params.reply_markup?.inline_keyboard[0][0].callback_data === `bwwho:${gid}:${admin}`));
  await message(dm('/delban\notherword'));
  assert.equal(native.prepare('SELECT count(*) AS n FROM banned_words').get().n, 1);
});

await verify('Bio rule guard retains the triggering message, routes by topic and restores after removal', async () => {
  await setEnvMap({ WORKER_URL: 'https://worker.example' });
  await click(`adv:${gid}:toggle:bio_link_detector`);
  assert.match(last('answerCallbackQuery').text, /ON/);
  assert(last('editMessageText').reply_markup.inline_keyboard.flat().some(button => button.callback_data === `ltr:open:bio:${gid}`));
  await setGroupSetting(gid, 'bio_link_alert_chat_id', '-1009876');
  bio = 'https://youtu.be/danger';
  const deleted = calls('deleteMessage').length;
  await handleBioMessage(msg('hi', { message_id: 25 }));
  assert.equal(calls('deleteMessage').length, deleted);
  const alerts = calls('sendMessage').filter(params => /bio link detected/i.test(params.text));
  assert.deepEqual(alerts.map(params => params.chat_id), [gid, -1009876]);
  assert.equal(alerts[0].message_thread_id, 19);
  assert.equal(native.prepare('SELECT count(*) AS n FROM phase4_bio_alerts WHERE chat_id=?').get(gid).n, 2);
  membership(student, 'restricted', { can_send_messages: false });
  bio = 'https://github.com/open';
  await handleBioMessage(msg('back', { message_id: 26 }));
  assert.match(last('sendMessage').text, /Automatically Unmuted/);
  assert.deepEqual(last('restrictChatMember').permissions, { can_send_messages: true, can_send_photos: false });
  membership(student, 'member');
});

await verify('Warnings issue atomic strikes, escalate to durable personal mute, report and reset', async () => {
  await click(`antispam_action:${gid}:warnings`);
  assert(last('editMessageText').reply_markup.inline_keyboard.flat().some(button => button.callback_data === `setlive:warn_max:2:${gid}`));
  await click(`setlive:warn_max:2:${gid}`);
  await click(`setlive:warn_dur:${gid}`);
  await message(dm('2 hours 15 minutes'));
  assert.match(last('sendMessage').text, /2 Hours 15 Minutes/);
  const warn = msg('/warn reason: spam', { from: actor(admin), reply_to_message: { from: actor(student) } });
  await Promise.all([handleWarningCommand(warn, 'warn', 'reason: spam'), handleWarningCommand(warn, 'warn', 'reason: spam')]);
  assert.equal(native.prepare('SELECT warning_count FROM group_warnings WHERE chat_id=?').get(gid).warning_count, 2);
  assert(await enforceWarningMute(msg('muted')));
  assert(calls('sendMessage').some(params => params.text.includes('muted (8100s)')));
  await handleWarningCommand(warn, 'warn', 'again');
  assert.match(last('sendMessage').text, /already has 2\/2/);
  await handleWarningCommand(warn, 'warns');
  assert.match(last('sendMessage').text, /2\/5/);
  await handleWarningCommand(warn, 'unwarn');
  assert.match(last('sendMessage').text, /WARNS CLEARED/);
  assert.equal(native.prepare('SELECT warning_count FROM group_warnings WHERE chat_id=?').get(gid).warning_count, 0);
});

await verify('Moderation aliases, live capability checks, owner/admin immunity and recent-ban shield', async () => {
  const target = uid => ({ from: actor(owner), reply_to_message: { from: actor(uid) } });
  await message(msg('Elisha ban because', target(student)));
  assert.match(last('sendMessage').text, /Action Alert|MODERATION ACTION ALERT/);
  assert(calls('sendMessage').some(params => /𝗕𝗔𝗡𝗡𝗘𝗗/.test(params.text) && /because/.test(params.text)));
  assert.equal(native.prepare('SELECT count(*) AS n FROM group_personal_mutes WHERE chat_id=?').get(gid).n, 0);
  assert.equal(await shieldedMemberAction('restrictChatMember')({ chat_id: gid, user_id: student, permissions: { can_send_messages: true } }), false);
  await message(msg('/unban', target(student)));
  assert(calls('sendMessage').some(params => /𝚄𝙽𝙱𝙰𝙽𝙽𝙴𝙳/.test(params.text)));
  const bans = calls('banChatMember').length;
  await message(msg('/ban', target(admin)));
  assert.match(last('sendMessage').text, /administrator/);
  await message(msg('/ban', target(owner)));
  assert.equal(calls('banChatMember').length, bans);
});

await verify('Smart moderation deletes only subsequent non-link messages and resolves old alert callbacks', async () => {
  native.prepare('INSERT INTO phase4_smart_mutes VALUES (?,?,?)').run(gid, student, Math.floor(Date.now() / 1000) + 90);
  assert.equal(await smartAutoDelete(msg('https://example.com')), false);
  assert(await smartAutoDelete(msg('quiet', { message_id: 33 })));
  assert.equal(last('deleteMessage').message_id, 33);
  await click(`sm:unmute:${gid}:${student}`, admin, group);
  assert.equal(last('answerCallbackQuery').text, '🔓 Auto-delete stopped.');
  assert.equal(await smartAutoDelete(msg('speak')), false);
});

await verify('Scheduled one-time ban list audit stores completion and leaves retries idempotent', async () => {
  await runBanListAutoclean();
  assert.equal(native.prepare('SELECT autoclean_v82_2 FROM ban_word_settings WHERE id=1').get().autoclean_v82_2, 1);
  assert.match(last('sendMessage').text, /AUTO-CLEANED ON BOOT/);
  const length = apiCalls.length;
  await runBanListAutoclean();
  assert.equal(apiCalls.length, length);
});

console.log(`Phase 4 moderation passed ${passed} groups`);

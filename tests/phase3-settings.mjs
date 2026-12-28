import assert from 'node:assert/strict';
import {registerHooks} from 'node:module';
import {pathToFileURL} from 'node:url';
import {readFileSync,writeFileSync} from 'node:fs';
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
const clean=bindings=>Object.fromEntries(Object.entries(bindings || {}).map(([k,v])=>[k.replace(/^:/,''),v]));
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
let admins=[], refuseDelete=false, refuseEdit=false, forumTopicId=100;
const api=new Proxy({},{get:(_,m)=>async p=>{
 apiCalls.push({m,p});
 if(m==='createForumTopic')return {message_thread_id:++forumTopicId};
 if(m==='getMe')return {id:700,username:'Elisha_m_bot'};
 if(m==='getChatMember')return memberships.get(`${p.chat_id}:${p.user_id}`) || {status:'member'};
 if(m==='getChatAdministrators')return admins;
 if(m==='deleteMessage' && refuseDelete)throw new Error('cannot delete');
 if(m==='editMessageText' && refuseEdit)throw new Error('permission denied');
 return {message_id:1};
}});
globalThis.phase1={dsl,sdk:{db,kv,api,tasks:{async enqueue(){}}}};
registerHooks({resolve(s,c,n){
 if(s==='sdk/db')return {url:'data:text/javascript,export const {table,integer,text,real,boolean,json,index,uniqueIndex,primaryKey,sql,eq,and,desc,asc,lt}=globalThis.phase1.dsl',shortCircuit:true};
 if(s==='sdk')return {url:'data:text/javascript,export const {db,kv,api,tasks,fetch,cache}=globalThis.phase1.sdk;export class InputFile{constructor(bytes,name){this.bytes=bytes;this.name=name;}}',shortCircuit:true};
 if(s.endsWith('/tg_api.js'))return {url:'data:text/javascript,export const api=globalThis.phase1.sdk.api',shortCircuit:true};
 return n(s,c);
}});
const entry=s=>pathToFileURL(process.cwd()+'/tgcloud/'+s+'.js');
globalThis.phase1.sdk.cache=kv;
kv.compareAndSwap = async (key, expected, value) => {
  const current = values.get(key) ?? null;
  if (JSON.stringify(current) !== JSON.stringify(expected)) return { ok: false, value: structuredClone(current) };
  values.set(key, structuredClone(value));
  return { ok: true, value: structuredClone(value) };
};
const schema=await import(entry('schema'));


const ai=await import(entry('lib/group_ai_settings'));
let groups=0;
const verify=async(name,fn)=>{await fn();groups++;console.log('PASS',name)};
const gid=-998866;
await verify('Python group-AI default/boolean/legacy priority normalization',async()=>{
 assert.equal((await ai.getGroupAiModes(gid)).text,false);
 assert.equal(ai.normalizeGroupAiModes(true).text,true);
 const legacy=ai.normalizeGroupAiModes({text:null,enabled:true,groupchatty:true,roastmode:true,flirtmode:true,ultraflirtmode:true});
 assert.equal(legacy.text,false);assert(legacy.ultraflirtmode);assert(!legacy.groupchatty&&!legacy.roastmode&&!legacy.flirtmode);
});
await verify('SQLite style exclusivity, enabling master text, and independent jump-in flags',async()=>{
 await ai.setGroupAiMode(gid,'jumpin',true);await ai.setGroupAiMode(gid,'jumpinnudge',true);
 await ai.setGroupAiMode(gid,'roastmode',true);let current=await ai.setGroupAiMode(gid,'flirtmode',true);
 assert(current.text&&current.flirtmode&&current.jumpin&&current.jumpinnudge);assert(!current.roastmode);
 current=await ai.toggleGroupAiMode(gid,'flirtmode');assert.equal(ai.groupAiPersonality(current),'neutral');assert(current.text&&current.jumpin);
 assert(native.prepare('SELECT data FROM group_ai_modes WHERE group_id=?').get(gid));
 await assert.rejects(ai.setGroupAiMode(gid,'invented',true),/Unknown Group AI mode: invented/);
});
await verify('Master OFF does not destroy stored personality or jump-in state',async()=>{
 await ai.setGroupAiMode(gid,'ultraflirtmode',true);const off=await ai.setGroupAiMode(gid,'text',false);
 assert(!off.text&&off.ultraflirtmode&&off.jumpin&&off.jumpinnudge);
});
const modes=await import(entry('lib/native_modes_settings'));
await verify('Native flags match Python defaults, booleans and SQLite timestamp/write semantics',async()=>{
 assert(await modes.getModeBool('guest_chat_mode'));assert(await modes.getModeBool('secretary_mode'));
 assert.equal(await modes.getModeFlag('bot2bot_max_turns'),'2');assert.equal(await modes.getModeFlag('missing'),'0');
 assert.equal(await modes.toggleModeFlag('inline_mode'),false);assert.equal(await modes.getModeFlag('inline_mode'),'0');
 await modes.setModeFlag('inline_mode',' YES ');assert(await modes.getModeBool('inline_mode'));
 assert(native.prepare('SELECT updated_at FROM native_mode_settings WHERE key=?').get('inline_mode').updated_at.endsWith(' IST'));
});
const roles=await import(entry('lib/settings_rbac'));
await verify('Live group switcher role filter preserves all accessible groups and sorts titles',async()=>{
 const rows=Array.from({length:25},(_,i)=>({id:-100000-i,title:String(25-i).padStart(2,'0')}));
 for(const row of rows)memberships.set(`${row.id}:700`,{status:'administrator'});
 assert.equal((await roles.getAccessibleSettingsGroups(8949872235,rows)).length,25);
 for(const row of rows)memberships.set(`${row.id}:33`,{status:'administrator',can_change_info:true});
 const allowed=await roles.getAccessibleSettingsGroups(33,rows);assert.equal(allowed.length,25);assert.equal(allowed[0].title,'01');
 assert.deepEqual(await roles.getAccessibleSettingsGroups(42,rows),[]);
});
const nativeControls=await import(entry('lib/native_controls'));
const nativeFirewall=await import(entry('lib/native_bot_firewall'));
const nativeOwner=8949872235;
const callback=(data,id=nativeOwner)=>({id:'test',data,from:{id},message:{chat:{id,type:'private'},message_id:1}});
await verify('Native Secretary/Bot2Bot Owner callbacks, pending save/cancel and exact replies',async()=>{
 apiCalls.length=0;await nativeControls.handleNativeControlCallback(callback('nmsec:away',42));assert.equal(apiCalls.at(-1).p.text,'Owner only.');
 await nativeControls.handleNativeControlCallback(callback('nmsec:away'));assert(await modes.getModeBool('secretary_away_mode'));
 await nativeControls.handleNativeControlCallback(callback('nmsec:editaway'));
 assert(await nativeControls.consumeNativeOwnerInput({from:{id:nativeOwner},chat:{id:nativeOwner,type:'private'},text:'x'.repeat(650)}));
 assert.equal((await modes.getModeFlag('secretary_away_text')).length,600);
 assert.equal(apiCalls.at(-1).p.text,'✅ Updated Secretary Away Auto-Reply message!');
 await nativeControls.handleNativeControlCallback(callback('nmb2b:add'));
 await nativeControls.consumeNativeOwnerInput({from:{id:nativeOwner},chat:{id:nativeOwner,type:'private'},text:'@@Trusted_Bot'});
 assert(native.prepare('SELECT * FROM bot2bot_whitelist WHERE bot_identifier=?').get('trusted_bot'));
 await nativeControls.handleNativeControlCallback(callback('nmsec:editaway'));
 await nativeControls.consumeNativeOwnerInput({from:{id:nativeOwner},chat:{id:nativeOwner,type:'private'},text:'cancel'});assert.equal(apiCalls.at(-1).p.text,'✖️ Cancelled.');
});
await verify('Native business connection, away reply and recovered deletion alert persist in SQLite',async()=>{
 await nativeControls.recordNativeBusinessConnection({id:'business',user:{id:123,first_name:'Business'},rights:{can_reply:true},is_enabled:true});
 assert.equal(native.prepare('SELECT can_reply FROM secretary_connections WHERE bc_id=?').get('business').can_reply,1);
 await modes.setModeFlag('secretary_away_text','Away reply');await modes.setModeFlag('secretary_away_mode','1');
 await nativeControls.nativeBusinessAway({business_connection_id:'business',from:{id:123,is_bot:false},chat:{id:123}});
 assert.equal(apiCalls.at(-1).p.text,'Away reply');assert.equal(apiCalls.at(-1).p.business_connection_id,'business');
 await nativeControls.cacheNativeBusinessMessage({chat:{id:123},message_id:8,text:'Recovered <text>'});
 await nativeControls.nativeDeletedBusinessMessages({business_connection_id:'business',chat:{id:123,first_name:'Sender'},message_ids:[8]});
 assert.equal(native.prepare('SELECT deleted_text FROM secretary_deleted_logs ORDER BY id DESC LIMIT 1').get().deleted_text,'Recovered <text>');
 assert(apiCalls.at(-1).p.text.includes('Recovered &lt;text&gt;'));assert.equal(apiCalls.at(-1).p.chat_id,nativeOwner);
});
await verify('Bot-to-Bot firewall enforces whitelist, duplicate suppression and circuit breaker',async()=>{
 assert.deepEqual(await nativeFirewall.evaluateNativeBotMessage(-771,0,99,'untrusted','Hello'),[false,'not_in_whitelist']);
 assert.deepEqual(await nativeFirewall.evaluateNativeBotMessage(-771,0,99,'trusted_bot','One'),[true,'ok']);
 assert.deepEqual(await nativeFirewall.evaluateNativeBotMessage(-771,0,99,'trusted_bot','One'),[false,'duplicate_loop_blocked']);
 assert.deepEqual(await nativeFirewall.evaluateNativeBotMessage(-771,0,99,'trusted_bot','Two'),[true,'ok']);
 assert.match((await nativeFirewall.evaluateNativeBotMessage(-771,0,99,'trusted_bot','Three'))[1],/max_consecutive_turns/);
 assert.equal((await nativeFirewall.evaluateNativeBotMessage(-771,0,99,'trusted_bot','Four'))[1],'circuit_breaker_cooldown');
 assert(native.prepare("SELECT value FROM native_control_counters WHERE key='b2b_blocked'").get().value>=3);
});
const live=await import(entry('lib/deep_p1_settings_live'));
await verify('Welcome/leave cards, topic customizer and large SQL config round-trip',async()=>{
 const group=-887766;
 native.prepare('INSERT INTO groups(id,title,chat_type,is_approved,is_bot_admin,created_at,updated_at,welcome_enabled) VALUES (?,?,?,?,?,?,?,?)').run(group,'Settings','supergroup',1,1,0,0,1);
 await live.saveCustomMsgCfg(group,'welcome',{text:'Welcome',mode:'first',delLast:true,threadId:77});
 const card=await live.renderLiveWelcomeHome(group);assert(card.text.includes('<b>Status:</b> On ✅'));
 assert.equal(card.reply_markup.inline_keyboard[2][1].text,'1️⃣ Send 1st join ✅');
 const custom=await live.renderCustomMsgBuilder(group,'welcome');assert(custom.text.includes('Topic: <code>#77</code>'));assert(custom.reply_markup.inline_keyboard.flat().some(b=>b.callback_data==='wcustom:'+group+':topic'));
 await live.saveCustomMsgCfg(group,'leave',{text:'x'.repeat(70000),threadId:55});
 assert.equal((await live.getCustomMsgCfg(group,'leave')).text.length,70000);
 const leave=await live.renderLiveLeaveHome(group);assert(leave.text.startsWith('🚪 <b>Leave Message</b>'));
});
const customizer=await import(entry('lib/settings_customizer'));
await verify('Rich HTML preserves UTF-16 entities, premium emoji, quotes and manual tags',async()=>{
 assert.equal(customizer.extractSettingsHtml({text:'<b>Manual</b>'}),'<b>Manual</b>');
 assert.equal(customizer.extractSettingsHtml({text:'😀 bold &',entities:[{type:'custom_emoji',offset:0,length:2,custom_emoji_id:'123'},{type:'bold',offset:3,length:4}]}),'<tg-emoji emoji-id="123">😀</tg-emoji> <b>bold</b> &amp;');
 assert.equal(customizer.extractSettingsHtml({text:'Quoted',entities:[{type:'blockquote',offset:0,length:6}]}),'<blockquote>Quoted</blockquote>');
 assert.equal(customizer.extractSettingsHtml({text:'let x=1;',entities:[{type:'pre',offset:0,length:8,language:'js'}]}),'<pre><code class="language-js">let x=1;</code></pre>');
});
await verify('Python button grammar preserves rows, shorthand URLs, popup/alert data and styles',async()=>{
 const parsed=customizer.parseSettingsButtons('Channel - t.me/YourChannel && Rules - popup: Follow rules\nAlert | alert: Be kind\nNews @channel');
 assert.deepEqual(parsed.map(r=>r.length),[2,1,1]);assert.equal(parsed[0][0].value,'https://t.me/YourChannel');
 const markup=customizer.settingsButtonMarkup(-887766,parsed);assert.equal(markup.inline_keyboard[0][1].callback_data,'wbtn:-887766:0:1');assert.equal(parsed[1][0].type,'alert');
 await live.saveCustomMsgCfg(-887766,'welcome',{buttons:parsed,buttonsRaw:'original'});
 await live.handleCustomizerPopup({id:'public',from:{id:41},data:'wbtn:-887766:1:0'});assert.equal(apiCalls.at(-1).p.text,'Be kind');assert.equal(apiCalls.at(-1).p.show_alert,true);
 const rendered=customizer.renderSettingsPlaceholders('{NAME} {SURNAME} {MENTION} {USERNAME} {GROUPNAME} {unknown}',{id:6,first_name:'A & B',last_name:'C',username:'abc'},'Group <title>');assert(rendered.includes('A &amp; B C'));assert(rendered.includes('tg://user?id=6'));assert(rendered.endsWith('Group &lt;title&gt; {unknown}'));
});
const cq=(data,id=nativeOwner)=>({id:'customizer',from:{id,first_name:'Owner'},message:{chat:{id},message_id:1},data});
await verify('Customizer prompts, text/buttons/media inputs, retries and denied-input silence',async()=>{
 const group=-887766;memberships.set(`${group}:700`,{status:'administrator'});roles.clearSettingsRoleCache(group);
 await live.handleDeepP1Callback(cq(`wcustom:${group}:text`));assert(apiCalls.at(-1).p.text.startsWith('<b>Owner</b>, send now the message you want to set!'));
 await live.tryConsumeDeepP1Wizard({from:{id:nativeOwner},chat:{id:nativeOwner,type:'private'},text:'Bold',entities:[{type:'bold',offset:0,length:4}]});
 assert.equal((await live.getCustomMsgCfg(group,'welcome')).text,'<b>Bold</b>');assert(apiCalls.at(-1).p.text.startsWith('✅ <b>Welcome text saved!</b>'));
 await live.handleDeepP1Callback(cq(`wcustom:${group}:buttons`));
 await live.tryConsumeDeepP1Wizard({from:{id:nativeOwner},chat:{id:nativeOwner,type:'private'},text:'invalid'});assert(apiCalls.at(-1).p.text.startsWith('❌ Invalid format.'));assert(await kv.get(`elisha:dp1_wiz:${nativeOwner}`));
 await live.tryConsumeDeepP1Wizard({from:{id:nativeOwner},chat:{id:nativeOwner,type:'private'},text:'Channel - @channel'});assert.equal((await live.getCustomMsgCfg(group,'welcome')).buttons[0][0].value,'https://t.me/channel');
 for(const type of ['photo','video','animation','document','sticker']){
  await live.handleDeepP1Callback(cq(`wcustom:${group}:media`));
  await live.tryConsumeDeepP1Wizard({from:{id:nativeOwner},chat:{id:nativeOwner,type:'private'},...(type==='photo'?{photo:[{file_id:'photo'}]}:{[type]:{file_id:type}})});
  assert.equal((await live.getCustomMsgCfg(group,'welcome')).mediaType,type);
  await live.handleDeepP1Callback(cq(`wcustom:${group}:see_media`));assert.equal(apiCalls.at(-1).m,'send'+type[0].toUpperCase()+type.slice(1));
 }
 const before=apiCalls.length;await kv.set('elisha:dp1_wiz:41',{kind:'wcustom_text',gid:group});await live.tryConsumeDeepP1Wizard({from:{id:41},chat:{id:41,type:'private'},text:'Denied'});assert(!apiCalls.slice(before).some(c=>['sendMessage','editMessageText'].includes(c.m)));assert.equal(await kv.get('elisha:dp1_wiz:41'),null);
});
await verify('Delete-last ownership lock, silent configuration changes and media sender dispatch',async()=>{
 const group=-887766;memberships.set(`${group}:700`,{status:'administrator'});memberships.set(`${group}:501`,{status:'administrator',can_change_info:true});memberships.set(`${group}:502`,{status:'administrator',can_change_info:true});roles.clearSettingsRoleCache(group);
 await live.saveCustomMsgCfg(group,'welcome',{delLast:false});
 await live.handleDeepP1Callback(cq(`wcustom:${group}:del_last`,501));assert.equal((await live.getCustomMsgCfg(group,'welcome')).delLast,true);
 const at=apiCalls.length;await live.handleDeepP1Callback(cq(`wcustom:${group}:del_last`,502));assert.equal((await live.getCustomMsgCfg(group,'welcome')).delLast,true);assert(apiCalls.slice(at).some(c=>c.m==='answerCallbackQuery'&&c.p.show_alert&&c.p.text.startsWith('✨ Locked!')));
 await live.handleDeepP1Callback(cq(`wcustom:${group}:del_last`));assert.equal((await live.getCustomMsgCfg(group,'welcome')).delLast,false);
 assert(!apiCalls.slice(at).some(c=>c.m==='sendMessage'&&c.p.chat_id===group));
 const sent=apiCalls.length;await customizer.sendSettingsMedia(api,{chat_id:group},'sticker','file','Caption');assert.equal(apiCalls[sent].m,'sendSticker');assert.equal(apiCalls[sent+1].m,'sendMessage');
});
await verify('Managed-bot SQL upserts preserve token/name, exact panel layout and owner-only deletion',async()=>{
 await nativeControls.saveManagedBot(809,'@helper_bot','Helper',nativeOwner,'fixture-token');await nativeControls.saveManagedBot(809,'','',nativeOwner,'');
 const stored=native.prepare('SELECT * FROM managed_bots WHERE bot_id=809').get();assert.equal(stored.bot_username,'helper_bot');assert.equal(stored.bot_token,'fixture-token');
 const panel=await nativeControls.renderManagedBots();assert(panel.text.includes('<b>Managed Sub-Bots:</b> <code>1</code>'));assert(panel.reply_markup.inline_keyboard[0][0].url.startsWith('https://t.me/newbot/Elisha_m_bot/elisha_helper_'));
 await nativeControls.handleNativeControlCallback(cq('nmbm:del:809',41));assert(native.prepare('SELECT * FROM managed_bots WHERE bot_id=809').get());assert.equal(apiCalls.at(-1).p.text,'Owner only.');
 await nativeControls.handleNativeControlCallback(cq('nmbm:del:809'));assert.equal(native.prepare('SELECT * FROM managed_bots WHERE bot_id=809').get(),undefined);
});
await verify('Source native hub layout, owner denial and durable callback mode toggles',async()=>{
 const view=await nativeControls.renderNativeModesHub();assert.equal(view.reply_markup.inline_keyboard.length,5);assert.equal(view.reply_markup.inline_keyboard[3][0].callback_data,'nmmodes:open:mybots');
 assert(view.text.includes('Inline-Style Callbacks:</b> 🟢 ACTIVE'));const before=await modes.getModeBool('secretary_mode');
 await nativeControls.handleNativeControlCallback(cq('nmmodes:tog:secretary_mode',41));assert.equal(await modes.getModeBool('secretary_mode'),before);
 await nativeControls.handleNativeControlCallback(cq('nmmodes:tog:secretary_mode'));assert.equal(await modes.getModeBool('secretary_mode'),!before);assert(apiCalls.some(c=>c.m==='answerCallbackQuery'&&c.p.text===`secretary_mode: ${!before?'ON':'OFF'}`));
});
await verify('Live utility editors use private prompts, persist plain text, and publish escaped copies', async () => {
  const group = -887766;
  const kind = 'utility_action:' + group + ':rules';
  const msg = { from: { id: nativeOwner }, chat: { id: nativeOwner, type: 'private' }, text: "A & B's rules" };
  assert.match((await live.renderLiveUtilityPanel(group)).text, /1\. Be respectful/);
  await live.handleDeepP1Callback(cq(kind));
  assert.equal(apiCalls.at(-1).m, 'editMessageText');
  assert.equal(apiCalls.at(-1).p.text, '📜 <b>Send New Group Rules Text:</b>');
  assert.equal(apiCalls.at(-1).p.reply_markup.inline_keyboard[0][0].callback_data, 'settings_utility:' + group);
  assert(await live.tryConsumeDeepP1Wizard(msg));
  await kv.delete('elisha:setlive_v1:' + group);
  assert.equal((await live.getLiveCfg(group)).rules_text, msg.text);
  await live.handleDeepP1Callback(cq('setlive:post_rules:' + group));
  assert.equal(apiCalls.at(-2).p.chat_id, group);
  assert.match(apiCalls.at(-2).p.text, /A &amp; B&#x27;s rules/);
  assert.equal(apiCalls.at(-1).p.text, '✅ Posted to group!');
  assert.equal(apiCalls.at(-1).p.show_alert, true);
  await live.handleDeepP1Callback(cq(kind));
  await live.handleDeepP1Callback(cq('settings_utility:' + group));
  assert.equal(await live.tryConsumeDeepP1Wizard(msg), false);
});

await verify('Engagement and broadcast toggles enforce the owner lock and stay silent in the group', async () => {
  const group = -887766;
  memberships.set(group + ':503', { status: 'administrator', can_change_info: true });
  const callbackIds = ['engagement_action:' + group + ':matching', 'broadcast_action:' + group + ':autotag'];
  const at = apiCalls.length;
  for (const data of callbackIds) {
    await live.handleDeepP1Callback(cq(data));
    assert.equal(apiCalls.at(-2).p.text, undefined);
    await live.handleDeepP1Callback(cq(data, 503));
    assert.equal(apiCalls.at(-1).p.show_alert, true);
    assert.match(apiCalls.at(-1).p.text, /^✨ Locked!/);
  }
  const cfg = await live.getLiveCfg(group);
  assert.equal(cfg.eng_matching, true);
  assert.equal(cfg.bc_autotag, true);
  assert(!apiCalls.slice(at).some(({ m }) => m === 'sendMessage'));
});

await verify('Native thread commands provision and list SQLite sidebar threads without duplicates', async () => {
  const { handleThreadCommand, handleThreadCallback } = await import(entry('lib/native_threads'));
  const msg = { chat: { type: 'private', id: 901 }, from: { id: 901 }, text: '/threads', message_id: 4 };
  assert(await handleThreadCommand(msg));
  assert.match(apiCalls.at(-1).p.text, /Active Sidebar Threads:<\/b> <code>4<\/code>/);
  assert(await handleThreadCallback(callback('nmthr:sync', 901)));
  assert.match(apiCalls.at(-1).p.text, /Synced <b>4<\/b>/);
  assert(await handleThreadCommand({ ...msg, text: '/newthread Electrostatics & Optics' }));
  assert.match(apiCalls.at(-1).p.text, /Electrostatics &amp; Optics/);
  assert.equal(native.prepare('SELECT COUNT(*) AS n FROM dm_private_threads WHERE user_id=901').get().n, 5);
  assert.equal(native.prepare("SELECT title FROM dm_private_threads WHERE user_id=901 AND thread_key='custom'").get().title, 'Electrostatics & Optics');
});

await verify('Guest mentions reply only to external group text and observe the chat cooldown', async () => {
  const { handleGuestMention } = await import(entry('lib/native_guest'));
  const msg = { chat: { type: 'supergroup', id: -999990 }, from: { id: 7002 }, text: 'Hi @Elisha_m_bot', message_id: 12 };
  assert.equal(await handleGuestMention({ ...msg, text: '/settings@Elisha_m_bot' }), false);
  assert.equal(await handleGuestMention({ ...msg, chat: { ...msg.chat, id: -887766 } }), false);
  assert(await handleGuestMention(msg));
  const payload = apiCalls.at(-1).p;
  assert.equal(payload.chat_id, msg.chat.id);
  assert.equal(payload.reply_parameters.message_id, msg.message_id);
  assert.equal(payload.reply_markup.inline_keyboard[0][0].url, 'https://t.me/Elisha_m_bot?start=guest');
  assert.equal(await handleGuestMention({ ...msg, from: { id: 7003 } }), false);
});

await verify('Native inline MCQs resolve callbacks and edit the inline message with source answer copy', async () => {
  native.prepare('INSERT INTO question_bank (id, subject, chapter, question_text, option_a, option_b, option_c, option_d, correct_option, question_hash) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)')
    .run(7700, 'Physics', 'Magnetism', 'Which law relates induced EMF to changes in magnetic flux?', 'Ohm', 'Faraday', 'Coulomb', 'Ampere', 'B', 'fixture-magnetism');
  const { inlineAskArticle, inlineMcqArticles, handleNativeInlineCallback } = await import(entry('lib/native_inline'));
  const [mcq] = await inlineMcqArticles('Magnetism');
  assert.deepEqual(mcq.reply_markup.inline_keyboard[0].map((button) => button.text), ['A', 'B', 'C', 'D']);
  assert(await handleNativeInlineCallback({ id: 'mcq', from: { id: 700 }, data: 'nminl:mcq:7700:B', inline_message_id: 'inline' }));
  assert.equal(apiCalls.at(-2).p.text, '✅ Sahi jawab!');
  assert.equal(apiCalls.at(-1).p.inline_message_id, 'inline');
  assert.match(apiCalls.at(-1).p.text, /Correct! Option \(B\)/);
  const article = await inlineAskArticle('Explain magnetic flux.');
  assert.match(article.reply_markup.inline_keyboard[0][0].callback_data, /^nminl:ask:[a-f0-9]{8}$/);
});

await verify('Owner catalog lists and searches source pages with protected pending input', async () => {
  const { handleGroupUiCommand, handleGroupUiCallback, consumeGroupUiInput } = await import(entry('lib/group_ui'));
  const chat = { id: nativeOwner, type: 'private' };
  const message = { chat, from: { id: nativeOwner }, message_id: 1 };
  await handleGroupUiCommand(message, 'ui');
  assert.match(apiCalls.at(-1).p.text, /Available group messages: <b>291<\/b>/);
  await handleGroupUiCallback(callback('egui:cat:commands:0'));
  const list = apiCalls.at(-1).p.reply_markup.inline_keyboard.flat();
  assert.equal(list.filter((entry) => entry.callback_data.startsWith('egui:item:')).length, 20);
  assert(list.some((entry) => entry.callback_data === 'egui:cat:commands:1'));
  await handleGroupUiCallback(callback('egui:search'));
  assert(await consumeGroupUiInput({ ...message, text: 'welcome.py' }));
  assert.match(apiCalls.at(-1).p.text, /Search results/);
  await handleGroupUiCallback(callback('egui:home', 501));
  assert.equal(apiCalls.at(-1).p.text, 'Owner-only control');
});

await verify('Catalog live group sends observe defaults, apply SQLite overrides and reset without affecting DMs', async () => {
  const { consumeGroupUiInput, handleGroupUiCallback, sendCatalogMessage, renderGroupUiOverride } = await import(entry('lib/group_ui'));
  const key = 'group_5b65de22a85976bd';
  const privateChat = { id: nativeOwner, type: 'private' };
  const group = { id: -887766, type: 'supergroup', title: 'Settings' };
  const msg = { chat: privateChat, from: { id: nativeOwner }, message_id: 1 };
  await sendCatalogMessage(api, key, group, 'sendMessage', { chat_id: group.id, text: 'Welcome A & B' });
  await handleGroupUiCallback(callback('egui:act:' + key + ':text'));
  assert(await consumeGroupUiInput({ ...msg, text: 'Custom {{original}}' }));
  await handleGroupUiCallback(callback('egui:act:' + key + ':buttons'));
  assert(await consumeGroupUiInput({ ...msg, text: 'invalid' }));
  assert.match(apiCalls.at(-1).p.text, /Use Label/);
  assert(await consumeGroupUiInput({ ...msg, text: 'Go | https://example.com' }));
  await sendCatalogMessage(api, key, group, 'sendMessage', { chat_id: group.id, text: 'Welcome A & B' });
  assert.equal(apiCalls.at(-1).p.text, 'Custom Welcome A &amp; B');
  assert.equal(apiCalls.at(-1).p.reply_markup.inline_keyboard[0][0].url, 'https://example.com');
  await sendCatalogMessage(api, key, privateChat, 'sendMessage', { chat_id: privateChat.id, text: 'Welcome' });
  assert.equal(apiCalls.at(-1).p.text, 'Welcome');
  await handleGroupUiCallback(callback('egui:act:' + key + ':reset'));
  const row = native.prepare('SELECT overrides, observed_count FROM group_ui_customizations WHERE item_key=?').get(key);
  assert.equal(row.overrides, '{}');
  assert.equal(row.observed_count, 2);
  assert.equal(renderGroupUiOverride('Hi {{name}}', '<b>{{name}}</b>', '<b>A</b>'), 'Hi A');
  assert.equal(renderGroupUiOverride('Hi {{missing}}', '', 'A'), null);
});

await verify('AutoQuiz alert timing validates custom input and keeps preferences scoped to the selected group', async () => {
  const { parseAlertTime, handleAlertTimingCallback, consumeAlertTimingInput } = await import(entry('lib/autoquiz_alert_settings'));
  const { loadAutoQuizConfig } = await import(entry('lib/autoquiz_daily'));
  assert.equal(parseAlertTime('1:05 pm'), '13:05');
  assert.equal(parseAlertTime('24:00'), null);
  await handleAlertTimingCallback(callback('aq:alstart_custom'));
  assert.match(apiCalls.at(-1).p.text, /SET CUSTOM 1ST ALERT START TIME/);
  const msg = { chat: { type: 'private', id: nativeOwner }, from: { id: nativeOwner }, message_id: 1 };
  assert(await consumeAlertTimingInput({ ...msg, text: '00:75' }));
  assert.match(apiCalls.at(-1).p.text, /Invalid time/);
  assert(await consumeAlertTimingInput({ ...msg, text: '7:30 AM' }));
  await handleAlertTimingCallback(callback('aq:alint_custom'));
  assert(await consumeAlertTimingInput({ ...msg, text: '60' }));
  const root = await loadAutoQuizConfig();
  assert.equal(root.groups[root.active_group_id].alert_start_time_ist, '07:30');
  assert.equal(root.groups[root.active_group_id].alert_interval_minutes, 60);
  assert.equal(root.groups[root.active_group_id].alert_cadence_mode, 'custom');
});

await verify('Quiz alert delivery honors configured IST start, cadence, replacement and launch cleanup', async () => {
  const { alertCadence, alertDue, istTimestamp, tickAutoQuizAlert } = await import(entry('lib/quiz_alert_delivery'));
  const group = {
    chat_id: -990401, thread_id: 19, group_title: 'Alert Test',
    alert_start_time_ist: '10:00', alert_cadence_mode: 'custom', alert_interval_minutes: 90,
    alert_delete_on_start: false,
  };
  const now = (time) => istTimestamp('2027-01-04', time);
  const due = now('20:00');
  const items = [{ subject: 'Physics', chapter: 'Flux' }];
  assert.equal(alertCadence(4200, 'smart').seconds, 2700);
  assert.equal(alertCadence(4200, 'hourly').seconds, 3600);
  assert.equal(alertCadence(4200, 'fast').seconds, 1800);
  assert.equal(alertCadence(4200, 'minimal').seconds, 7200);
  assert.equal(alertCadence(7200, 'custom', 90).seconds, 5400);
  assert.equal(alertDue(now('09:59'), due, group), null);
  const events = [];
  const fake = {
    async getChat() { return { type: 'supergroup', title: 'Alert Test' }; },
    async sendMessage(payload) { events.push(payload); return { message_id: events.length }; },
    async deleteMessage(payload) { events.push(payload); return true; },
  };
  native.prepare('INSERT INTO group_ui_customizations(item_key, overrides) VALUES (?,?)')
    .run('group_autoquiz_alert_v1', JSON.stringify({ text: 'Custom {{title}} · {{total_questions}}' }));
  assert(await tickAutoQuizAlert(group, items, now('10:00'), due, fake));
  assert.equal(events[0].message_thread_id, 19);
  assert.match(events[0].text, /^Custom MONDAY QUIZ • 04 Jan · 10/i);
  assert.equal(await tickAutoQuizAlert(group, items, now('11:29'), due, fake), false);
  assert(await tickAutoQuizAlert(group, items, now('11:30'), due, fake));
  assert.equal(events[1].message_id, 1);
  assert.equal(events.length, 3);
  await tickAutoQuizAlert(group, items, due, due, fake);
  assert.equal(events.length, 3);
  await tickAutoQuizAlert({ ...group, alert_delete_on_start: true }, items, due, due, fake);
  assert.equal(events[3].message_id, 3);
  assert.equal(await tickAutoQuizAlert({ ...group, alerts_enabled: false }, items, now('12:00'), due, fake), false);
});

await verify('Inline whisper aliases are personal and one-time claims are atomic', async () => {
  const { parseInlineWhisper, inlinePrivacyArticles, handleInlinePrivacyCallback } = await import(entry('lib/native_inline_privacy'));
  assert.deepEqual(parseInlineWhisper('a private note @receiver,10002'), {
    preference: '', refs: ['@receiver', '10002'], secret: 'a private note',
  });
  assert.equal(parseInlineWhisper('ask a question @receiver'), null);
  const results = await inlinePrivacyArticles('aburn @receiver a private note', { id: 10001, first_name: 'Sender' }, 'Elisha_m_bot', {
    async getChat() { throw new Error('not found'); },
  });
  assert(results.whisper);
  assert.equal(results.articles.length, 4);
  assert.match(results.articles[0].id, /^wh_anon_burn_/);
  for (const article of results.articles) assert(!JSON.stringify(article).includes('a private note'));
  const data = results.articles[0].reply_markup.inline_keyboard[0][0].callback_data;
  await handleInlinePrivacyCallback({ id: 'denied', from: { id: 10003 }, data });
  assert.match(apiCalls.at(-1).p.text, /Only @receiver/);
  const from = { id: 10002, username: 'receiver' };
  await Promise.all([
    handleInlinePrivacyCallback({ id: 'open-1', inline_message_id: 'whisper', from, data }),
    handleInlinePrivacyCallback({ id: 'open-2', inline_message_id: 'whisper', from, data }),
  ]);
  assert.equal(apiCalls.filter((call) => call.m === 'answerCallbackQuery' && call.p.text?.includes('a private note')).length, 1);
  assert(apiCalls.some((call) => call.m === 'editMessageText' && call.p.inline_message_id === 'whisper' && call.p.text.includes('Burned anonymous whisper')));
  await handleInlinePrivacyCallback({ id: 'history', from, data: 'nminl:ch:10001:all:1' });
  assert.equal(apiCalls.at(-1).p.text, '🔐 Chat History is Owner-only.');
});

await verify('Native inline series uses source dates and rolls into the next season', async () => {
  const { inlineSeriesArticle } = await import(entry('lib/native_inline_series'));
  const finale = inlineSeriesArticle(new Date('2027-03-30T05:00:00Z'));
  assert.equal(finale.id, 'series_113');
  assert.match(finale.input_message_content.message_text, /Day 113 \/ 113 · Tue, 30 Mar · GRAND FINALE/);
  const next = inlineSeriesArticle(new Date('2027-03-31T05:00:00Z'));
  assert.equal(next.id, 'series_1');
  assert.match(next.input_message_content.message_text, /S2 · Day 1 \/ 100 · Wed, 31 Mar · Ep 01/);
});

await verify('Alert refresh edits the current topic and launch cleans all tracked topics once', async () => {
  const { istTimestamp, refreshAutoQuizAlert, tickAutoQuizAlert } = await import(entry('lib/quiz_alert_delivery'));
  const today = (clock) => istTimestamp('2027-01-04', clock);
  const base = { chat_id: -992401, group_title: 'Cross topic', enabled: true, question_count: 7 };
  const first = { ...base, thread_id: 31 };
  const second = { ...base, thread_id: 32 };
  const items = [{ subject: 'Physics', chapter: 'Flux' }];
  const due = today('20:00');
  const events = [];
  let id = 100;
  const client = {
    async getChat() { return { id: base.chat_id, type: 'supergroup', title: 'Cross topic' }; },
    async sendMessage(payload) { events.push(['send', payload]); return { message_id: ++id }; },
    async editMessageText(payload) { events.push(['edit', payload]); return { message_id: payload.message_id }; },
    async deleteMessage(payload) { events.push(['delete', payload]); return true; },
  };
  assert(await tickAutoQuizAlert(first, items, today('10:00'), due, client));
  assert(await tickAutoQuizAlert(second, items, today('10:00'), due, client));
  assert.deepEqual(events.map(([action, payload]) => [action, payload.message_thread_id]), [['send', 31], ['send', 32]]);
  await refreshAutoQuizAlert({ ...second, question_count: 12 }, items, today('10:04'), due, { client });
  assert.equal(events.at(-1)[0], 'edit');
  assert.equal(events.at(-1)[1].message_id, 102);
  assert.equal(events.at(-1)[1].text, 'Custom Monday QUIZ • 04 Jan · 12');
  await tickAutoQuizAlert(first, items, due, due, client);
  assert.deepEqual(events.filter(([action]) => action === 'delete').map(([, payload]) => payload.message_id), [101, 102]);
  await tickAutoQuizAlert(first, items, due, due, client);
  assert.equal(events.filter(([action]) => action === 'delete').length, 2);
});

await verify('Phase 2 group access refusal uses the catalog without changing the owner gate', async () => {
  const { botAccessCommand } = await import(entry('lib/bot_access'));
  const key = 'group_67a712408b50d8e3';
  native.prepare('INSERT INTO group_ui_customizations (item_key, overrides) VALUES (?, ?)').run(key, '{"text":"Open the private control panel."}');
  const chat = { id: -991302, type: 'group' };
  const before = apiCalls.length;
  await botAccessCommand({ chat, from: { id: 501 } });
  assert.equal(apiCalls.length, before);
  await botAccessCommand({ chat, from: { id: nativeOwner } });
  assert.equal(apiCalls.at(-1).p.text, 'Open the private control panel.');
  assert.equal(native.prepare('SELECT observed_count FROM group_ui_customizations WHERE item_key = ?').get(key).observed_count, 1);
});

await verify('Whisper channel auth stores only confirmed links and disallows recycled aliases', async () => {
  const { verifyWhisperChannel } = await import(entry('lib/native_channel_verification'));
  const target = { id: -1009920000, username: 'scholars', label: 'Scholars' };
  let lookups = 0;
  const client = {
    async getChat({ chat_id }) {
      return { id: chat_id === '@scholars' ? -1009920001 : target.id, type: 'channel', username: 'scholars', linked_chat_id: -1009920010 };
    },
    async getChatMember({ chat_id, user_id }) {
      lookups++;
      if (user_id === 701 && chat_id === target.id) return { status: 'administrator' };
      if (user_id === 702 && chat_id === target.id) throw new Error('member unavailable');
      return { status: user_id === 702 && chat_id === -1009920010 ? 'creator' : 'member' };
    },
  };
  assert((await verifyWhisperChannel(client, 701, target)).authorized);
  assert((await verifyWhisperChannel(client, 701, target)).authorized);
  assert.equal(lookups, 1);
  assert.equal((await verifyWhisperChannel(client, 701, { username: 'scholars' })).authorized, false);
  assert((await verifyWhisperChannel(client, 702, target, -1009920010)).authorized);
  assert.equal((await verifyWhisperChannel(client, 703, target)).authorized, false);
  assert.equal(native.prepare('SELECT COUNT(*) AS count FROM wh_channel_links').get().count, 2);
});

await verify('Shared native inline history cannot use the private inbox as an archive', async () => {
  const { handleInlinePrivacyCallback } = await import(entry('lib/native_inline_privacy'));
  await kv.set('elisha:nminl_cfg_v8', { chat_history_owner_only: false });
  await handleInlinePrivacyCallback({
    id: 'inline-archive', data: 'nminl:ch:1234:all:1', from: { id: nativeOwner }, inline_message_id: 'archive',
  });
  assert.equal(apiCalls.at(-1).p.text, '📜 No group Chat Archive is connected.');
  await handleInlinePrivacyCallback({
    id: 'inline-member', data: 'nminl:ch:1234:all:1', from: { id: 505 }, inline_message_id: 'archive',
  });
  assert.equal(apiCalls.at(-1).p.text, '🔐 Chat History is Owner-only.');
  await kv.delete('elisha:nminl_cfg_v8');
});

console.log(`PASS ${groups} Phase 3 group-state integration groups`);

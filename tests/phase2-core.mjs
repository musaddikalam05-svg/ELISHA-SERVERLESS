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
 eq:(c,v)=>({c,v}),and:(...preds)=>preds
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
 select(){let table,predicate;return {from(t){table=t;return this},where(p){predicate=p;return this},async get(){return db.get('SELECT * FROM '+table.tableName+' WHERE '+predicate.c.name+'=:id',{':id':predicate.v});}};}
};
const values=new Map(),apiCalls=[];
const kv={async get(k){return structuredClone(values.get(k)??null)},async set(k,v){values.set(k,structuredClone(v));},async add(k,v){if(values.has(k))return false;values.set(k,v);return true;},async delete(k){values.delete(k);}};
const memberships=new Map();
let admins=[], refuseDelete=false, refuseEdit=false;
const api=new Proxy({},{get:(_,m)=>async p=>{
 apiCalls.push({m,p});
 if(m==='getMe')return {id:700,username:'Elisha_m_bot'};
 if(m==='getChatMember')return memberships.get(`${p.chat_id}:${p.user_id}`) || {status:'member'};
 if(m==='getChatAdministrators')return admins;
 if(m==='deleteMessage' && refuseDelete)throw new Error('cannot delete');
 if(m==='editMessageText' && refuseEdit)throw new Error('permission denied');
 return {message_id:1};
}});
globalThis.phase1={dsl,sdk:{db,kv,api,tasks:{async enqueue(){}}}};
registerHooks({resolve(s,c,n){
 if(s==='sdk/db')return {url:'data:text/javascript,export const {table,integer,text,real,boolean,json,index,uniqueIndex,primaryKey,sql,eq,and}=globalThis.phase1.dsl',shortCircuit:true};
 if(s==='sdk')return {url:'data:text/javascript,export const {db,kv,api,tasks}=globalThis.phase1.sdk',shortCircuit:true};
 if(s.endsWith('/tg_api.js'))return {url:'data:text/javascript,export const api=globalThis.phase1.sdk.api',shortCircuit:true};
 return n(s,c);
}});
const entry=s=>pathToFileURL(process.cwd()+'/tgcloud/'+s+'.js');
const schema=await import(entry('schema'));

const ui=JSON.parse(readFileSync('tests/fixtures/phase2-ui.json','utf8'));
const help=await import(entry('lib/help_center'));
let passed=0;
const verify=async(label,fn)=>{await fn();passed++;console.log('PASS',label)};
await verify('Python source oracle: all help layouts, pages, category fallback and role filtering',async()=>{
 for(const c of ui.help){
  const actual=c.kind==='home'?help.buildHelpHomeView(c.owner):c.kind==='az'?help.buildAzView(c.page,c.owner):help.buildCategoryView(c.category,c.page,c.owner);
  assert.deepEqual(actual,{text:c.text,reply_markup:c.reply_markup},JSON.stringify([c.kind,c.category,c.page,c.owner]));
 }
});
const premium=await import(entry('lib/premium_ui_v102'));
await verify('Python source oracle: button style classification',async()=>{
 for(const c of ui.buttons){assert.equal(premium.classifyButtonStyle(c.button),c.style,JSON.stringify(c.button));assert.equal(premium.decorateButtonTextWithEmoji(c.button.text,{style:c.style,isUrl:Boolean(c.button.url),isWebapp:Boolean(c.button.web_app)}),c.decorated,JSON.stringify(c.button));}
});
await verify('Python source oracle: quote formatting and parse modes',async()=>{
 for(const c of ui.quotes){const r=premium.formatPremiumQuoteText(c.text,c.mode,{isCaption:c.caption,cfg:premium.DEFAULT_PUI_CONFIG});assert.equal(r.text,c.result);assert.equal(r.parseMode??null,c.parseMode??null);}
});
const owner=8949872235,gid=-10012345;
const cq=(data,id=owner)=>({id:'q',from:{id,first_name:'Tester'},data,message:{chat:{id:owner,type:'private'},message_id:7}});
await verify('Help owner denial, close fallback, unknown route and non-not-modified errors',async()=>{
 apiCalls.length=0;await help.handleHelpCallback(cq('elhelp:cat:owner:0',42));
 assert.equal(apiCalls.at(-1).p.text,'⛔ Owner Only — You do not have permission to open Owner commands.');assert(apiCalls.at(-1).p.show_alert);
 refuseDelete=true;await help.handleHelpCallback(cq('elhelp:close'));refuseDelete=false;
 assert(apiCalls.some(c=>c.m==='answerCallbackQuery'&&c.p.text==='Closed'));
 assert.equal(apiCalls.at(-1).m,'editMessageReplyMarkup');assert.equal(apiCalls.at(-1).p.reply_markup,null);
 await help.handleHelpCallback(cq('elhelp:unknown'));assert.equal(apiCalls.at(-1).p.text,help.buildHelpHomeView(true).text);
 refuseEdit=true;await assert.rejects(help.handleHelpCallback(cq('elhelp:home')),/permission denied/);refuseEdit=false;
});
const rbac=await import(entry('lib/settings_rbac'));
await verify('Settings RBAC checks bot admin, Change Group Info, group creator, anonymous denial and force refresh',async()=>{
 memberships.set(`${gid}:33`,{status:'administrator',can_change_info:true});
 assert.equal(await rbac.getSettingsActorRole(gid,33),null);
 memberships.set(`${gid}:700`,{status:'administrator'});
 assert.equal(await rbac.getSettingsActorRole(gid,33,{force:true}),'admin');
 memberships.set(`${gid}:34`,{status:'administrator',can_change_info:false});
 memberships.set(`${gid}:35`,{status:'creator'});
 assert.equal(await rbac.getSettingsActorRole(gid,34),null);
 assert.equal(await rbac.getSettingsActorRole(gid,35),'group_owner');
 assert.equal(await rbac.getSettingsActorRole(gid,1087968824),null);
 assert.equal(await rbac.getSettingsActorRole(-999,owner),'bot_owner');
 assert.equal(rbac.extractSettingsGroupId('settings_welcome:-10012345:on'),gid);
 assert(rbac.isSettingsCallback('settings_welcome:-1'));assert(!rbac.isSettingsCallback('adv:-1:media'));
 assert(rbac.advToggleIsTurningOn('media_photo',false));assert(!rbac.advToggleIsTurningOn('forwards_allowed',true));
});
await verify('Three-tier setting locks persist, cannot downgrade and enforce exact denial messages',async()=>{
 await rbac.recordSettingEnabled(gid,'qr','QR Code Blocker',33,'admin','Tester');
 assert.deepEqual(await rbac.checkCanDisableSetting(gid,'qr','QR Code Blocker',34,'admin'),[false,'✨ Locked!\n\nQR Code Blocker was turned ON by Tester (Admin).\nOnly Tester, the Group Owner, or Bot Owner can turn it OFF.']);
 assert.deepEqual(await rbac.checkCanDisableSetting(gid,'qr','QR Code Blocker',33,'admin'),[true,'']);
 await rbac.recordSettingEnabled(gid,'qr','QR Code Blocker',owner,'bot_owner','Owner');
 await rbac.recordSettingEnabled(gid,'qr','QR Code Blocker',35,'group_owner','Creator');
 assert.equal((await rbac.getSettingLock(gid,'qr')).locked_by_role,'bot_owner');
 assert.equal((await rbac.checkCanDisableSetting(gid,'qr','QR Code Blocker',35,'group_owner'))[0],false);
 assert(await rbac.enforceToggleLock(cq('test'),gid,'qr','QR Code Blocker',false));assert.equal(await rbac.getSettingLock(gid,'qr'),null);
 assert(await rbac.enforceToggleLock(cq('test',33),gid,'qr','QR Code Blocker',true));
 assert.equal((await rbac.getSettingLock(gid,'qr')).locked_by_id,33);
});
const access=await import(entry('lib/bot_access'));
await verify('Botaccess Owner-only, DM-only, live groups, new-admin default OFF and SQLite toggle round-trip',async()=>{
 apiCalls.length=0;await access.botAccessCommand({from:{id:42},chat:{id:42,type:'private'}});assert.equal(apiCalls.length,0);
 await access.botAccessCommand({from:{id:owner},chat:{id:gid,type:'supergroup'}});assert.equal(apiCalls.at(-1).p.text,"📩 Please use /botaccess in the bot's private chat.");
 native.prepare('INSERT INTO groups(id,title,chat_type,is_approved,is_bot_admin,created_at,updated_at) VALUES (?,?,?,?,?,?,?)').run(gid,'Study','supergroup',1,1,0,0);
 memberships.set(`${gid}:700`,{status:'administrator'});
 await access.botAccessCommand({from:{id:owner},chat:{id:owner,type:'private'}});assert.equal(apiCalls.at(-1).p.reply_markup.inline_keyboard[0][0].callback_data,`ba_group:${gid}`);
 admins=[{user:{id:33,first_name:'Admin',username:'admin'}}];
 await access.botAccessCallback(cq(`ba_group:${gid}`));assert.equal(apiCalls.at(-1).p.reply_markup.inline_keyboard[0][0].text,'🙂‍↔️ Admin (@admin)');
 await access.botAccessCallback(cq(`ba_admin:${gid}:33`));assert.match(apiCalls.at(-1).p.text,/access: \*\*OFF\*\*/);
 await access.botAccessCallback(cq(`ba_toggle:${gid}:33`));assert.equal(native.prepare('SELECT enabled FROM quiz_manager_access WHERE user_id=33').get().enabled,1);
 await access.botAccessCallback(cq(`ba_toggle:${gid}:33`));assert.equal(native.prepare('SELECT enabled FROM quiz_manager_access WHERE user_id=33').get().enabled,0);
 apiCalls.length=0;await access.botAccessCallback(cq(`ba_toggle:${gid}:33`,42));assert.equal(apiCalls.length,0);
});
const memory=await import(entry('lib/group_ai_memory'));
await verify('Group AI memory expiry, per-group/per-member isolation, chronological order and payload fields',async()=>{
 await memory.saveGroupMessage(gid,33,'Admin',null,' first ');
 await memory.saveGroupMessage(gid-1,33,'Other','other','other group');
 await memory.saveGroupMessage(gid,34,'Member','member','second');
 native.prepare("INSERT INTO group_ai_memory(group_id,user_id,user_name,message_text,created_at) VALUES (?,?,?,?,?)").run(gid,33,'Expired','old','2000-01-01T00:00:00');
 assert.equal(await memory.cleanupGroupMemory(gid),1);
 assert.equal((await memory.getGroupMemory(gid)).length,2);
 assert.deepEqual((await memory.getMemberGroupMemory(gid,33)).map(r=>r.message_text),['first']);
 native.prepare("UPDATE group_ai_memory SET created_at=? WHERE group_id=? AND message_text='first'").run(new Date(Date.now()-1000).toISOString(),gid);
 const rows=await memory.formatGroupMemory(gid);assert.equal(rows[0].message,'first');
 assert.deepEqual(Object.keys(rows[0]),['user_id','user_name','username','message','created_at']);
 await memory.saveGroupMessage(gid,33,'Admin',null,' ');assert.equal((await memory.getGroupMemory(gid)).length,2);
});
const start=await import(entry('lib/start_ui'));
await verify('Start registry preserves first start and excludes bots/Owners',async()=>{
 await start.recordPrivateStart({id:42,first_name:'Before'});
 const before=native.prepare('SELECT * FROM scholars_dm_recipients WHERE id=42').get();
 await start.recordPrivateStart({id:42,first_name:'After',username:'after'});
 const after=native.prepare('SELECT * FROM scholars_dm_recipients WHERE id=42').get();
 assert.equal(after.first_started_at,before.first_started_at);assert.equal(after.first_name,'After');
 await start.recordPrivateStart({id:owner,first_name:'Owner'});await start.recordPrivateStart({id:43,is_bot:true});
 assert.equal(native.prepare('SELECT COUNT(*) AS n FROM scholars_dm_recipients').get().n,1);
});
await verify('Welcome graphemes, disabled animation and YPT result branches',async()=>{
 assert.deepEqual(start.splitStartGraphemes('🇮🇳👨‍👩‍👦क़'),['🇮🇳','👨‍👩‍👦','क़']);
 assert.deepEqual(start.buildStartFrames('abc',18),['a▌','ab▌']);
 assert.deepEqual(start.buildStartFrames('x',18),[]);
 values.set('elisha:env_map',{ELISHA_START_ANIM:'0'});
 await start.sendStartWelcome({chat:{id:42},from:{id:42}},{text:'Welcome',reply_markup:{inline_keyboard:[]}});
 assert.equal(apiCalls.at(-1).p.text,'Welcome');values.delete('elisha:env_map');
 assert.match(start.buildYptStartReply({first_name:'A&B'},true,'https://test'),/A&amp;B/);
 assert.match(start.buildYptStartReply({},false,'https://test'),/Already Registered/);
 assert.match(start.buildYptStartReply({},null,'https://test'),/temporarily unavailable/);
});
const telemetry=await import(entry('lib/menu_telemetry'));
await verify('Pro launch telemetry exact fields, truncation, durable count and newest-first reads',async()=>{
 for(let i=0;i<25;i++)await telemetry.logProLaunch('poll','Q'.repeat(130),gid,'G'.repeat(90),3,2,owner);
 assert.equal(await telemetry.countProLaunches(),25);
 const rows=await telemetry.recentProLaunches();assert.equal(rows.length,8);assert.equal(rows[0].id,25);
 assert.equal(rows[0].title.length,120);assert.equal(rows[0].target_title.length,80);
 assert.equal(rows[0].created_by,owner);assert.equal(rows[0].target_chat_id,gid);assert.equal(rows[0].sent_items,2);assert.equal(rows[0].total_items,3);
 assert(rows[0].ts>0);assert.equal((await telemetry.recentProLaunches(30)).length,25);
});
const drip=await import(entry('lib/drip_explanation'));
await verify('Drip start seam exact answer authorization, private routing, cached delivery and unavailable fallback',async()=>{
 const msg={from:{id:42},chat:{id:42,type:'private'}};
 assert.equal(await drip.deliverDripStartDeepLink(msg,'unknown'),false);
 assert.equal(await drip.deliverDripStartDeepLink({...msg,chat:{id:gid,type:'supergroup'}},'dripexp_ABC'),true);
 await drip.deliverDripStartDeepLink(msg,'dripexp_ABC');assert.match(apiCalls.at(-1).p.text,/answer that exact Drip Practice poll/);
 native.prepare('INSERT INTO drip_poll_answers(poll_id,user_id,is_correct,points) VALUES (?,?,?,?)').run('ABC',42,1,1);
 await drip.deliverDripStartDeepLink(msg,'dripexp_ABC');assert.match(apiCalls.at(-1).p.text,/couldn.t generate/);
 native.prepare('INSERT INTO drip_poll_tracking(poll_id,chat_id,question_text,correct_option,explanation) VALUES (?,?,?,?,?)').run('ABC',gid,'A&B?','A','[DRIP_AI_V8] '+ 'Detailed explanation. '.repeat(5));
 await drip.deliverDripStartDeepLink(msg,'dripexp_ABC');assert.equal(apiCalls.at(-1).p.text,'✅ Your Drip Practice explanation has been sent above.');
 assert(apiCalls.at(-2).p.text.includes('A&amp;B?'));
});
await verify('Live native quiz telemetry uses quiz and run tables rather than All-Day configuration counts',async()=>{
 const expected=native.prepare('SELECT COUNT(*) AS n FROM quizzes').get().n;
 const stats=await telemetry.readMenuQuizTelemetry();assert.equal(stats.quizzesSaved,expected);
 for(const [key,statuses] of [['runsActive',['running','active','in_progress','live']],['runsScheduled',['scheduled','pending']],['runsCompleted',['completed','finished','done']]]){
  const rows=native.prepare('SELECT LOWER(status) AS status FROM quiz_runs').all();assert.equal(stats[key],rows.filter(r=>statuses.includes(r.status)).length);
 }
});
await verify('Night/Class/Emergency/Silence parent locks and pending-input revocation',async()=>{
 for(const [key,label] of [['night_mode','Night Mode'],['class_mode','Class Mode'],['emergency_mute','Emergency Mute'],['total_silence','Total Silence']]){
  await rbac.recordSettingEnabled(gid,key,label,owner,'bot_owner','Owner');
  assert.equal(await rbac.canApplySettingsInput(gid,33,key,label),false);
  assert.equal(await rbac.canApplySettingsInput(gid,owner,key,label),true);
  assert.equal(await rbac.enforceParentLock(cq('test',33),gid,key,label),false);
  assert(apiCalls.at(-1).p.text.startsWith('✨ Locked!'));
  await rbac.clearSettingLock(gid,key);
 }
 assert.equal(await rbac.canApplySettingsInput(gid,33),true);
 memberships.set(`${gid}:33`,{status:'member'});
 assert.equal(await rbac.canApplySettingsInput(gid,33),false);
 memberships.set(`${gid}:33`,{status:'administrator',can_change_info:true});
});
const blockGate=await import(entry('lib/advanced_block_gate'));
await verify('Advanced block/detail owner/admin/member and locked-parent gate matrix',async()=>{
 rbac.clearSettingsRoleCache();
 const code='block_bots', key='block:'+code;
 for(const action of ['bview','btog','bpen','bex','brm','brogue']){
  assert.equal(await blockGate.allowAdvancedBlockCallback(cq(`adv:${gid}:${action}:${code}:1`,42)),false);
 }
 assert.equal(await blockGate.allowAdvancedBlockCallback(cq(`adv:${gid}:btog:${code}:1`)),true);
 for(const action of ['btog','bpen','bex','brm','brogue']){
  await rbac.recordSettingEnabled(gid,key,'Block adding bots',owner,'bot_owner','Owner');
  assert.equal(await blockGate.allowAdvancedBlockCallback(cq(`adv:${gid}:${action}:${code}:0`,33)),false);
  assert.equal(await blockGate.allowAdvancedBlockCallback(cq(`adv:${gid}:${action}:${code}:0`)),true);
 }
 await rbac.clearSettingLock(gid,key);
 assert.equal(await blockGate.allowAdvancedBlockCallback(cq(`adv:${gid}:btog:${code}:1`,33)),true);
 assert.equal((await rbac.getSettingLock(gid,key)).locked_by_id,33);
 await rbac.clearSettingLock(gid,key);
});
console.log(`${passed} Phase 2 groups passed (${ui.help.length} source-derived help views, ${ui.buttons.length} button cases, ${ui.quotes.length} quotes).`);

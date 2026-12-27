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
 if(m==='sendPoll')return {message_id:1,poll:{id:'poll-'+apiCalls.length}};
 return {message_id:1};
}});
globalThis.phase1={dsl,sdk:{db,kv,api,tasks:{async enqueue(){}}}};
registerHooks({resolve(s,c,n){
 if(s==='sdk/db')return {url:'data:text/javascript,export const {table,integer,text,real,boolean,json,index,uniqueIndex,primaryKey,sql,eq,and,desc,asc,lt}=globalThis.phase1.dsl',shortCircuit:true};
 if(s==='sdk')return {url:'data:text/javascript,export const {db,kv,api,tasks,fetch}=globalThis.phase1.sdk',shortCircuit:true};
 if(s.endsWith('/tg_api.js'))return {url:'data:text/javascript,export const api=globalThis.phase1.sdk.api',shortCircuit:true};
 return n(s,c);
}});
const entry=s=>pathToFileURL(process.cwd()+'/tgcloud/'+s+'.js');
const schema=await import(entry('schema'));


const queued=[];
globalThis.phase1.sdk.tasks.enqueue=async(name,input,opts)=>queued.push({name,input,opts});
globalThis.phase1.sdk.fetch=async()=>({ok:true,json:async()=>({choices:[{message:{content:JSON.stringify([{q:'Test?',o:['One','Two'],a:0,e:'Explanation'}])}}]})});
const views=await import(entry('lib/menu_studio_views'));
const batch=await import(entry('lib/menu_studio_batch'));
const studio=await import(entry('lib/menu_pro_studio'));
const owner=8949872235,uid=42,gid=-100777;
const click=(action,id=owner)=>studio.handleStudioCallback({id:'cq',data:'mpro:'+action,from:{id,first_name:'Test'},message:{chat:{id,type:'private'},message_id:1}});
let count=0;
const verify=async(name,fn)=>{await fn();count++;console.log('PASS',name)};
await verify('Four fixed Python templates, selection applies source fields, no invented CRUD',async()=>{
 assert.equal(views.QUICK_TEMPLATES.length,4);
 assert.equal(views.studioTemplatesView().reply_markup.inline_keyboard.length,5);
 values.set('elisha:env_map',{GROQ_API_KEY:'test'});
 await click('tpl:bio_rapid');
 const d=await studio.readStudioDraft('elisha:mpro_ai_draft:'+owner);assert.equal(d.subject,'Botany');assert.equal(d.count,15);assert.equal(d.items.length,1);
});
await verify('AI and poll previews use source first-five/first-six layouts and destination actions',async()=>{
 const items=Array.from({length:8},()=>({question:'A&B?',options:['One','Two'],correct_idx:0,explanation:'Why'}));
 assert(views.studioPreviewView('ai',items).text.includes('+3 more questions ready to launch…'));
 assert(views.studioPreviewView('poll',items).text.includes('+2 more polls…'));
 assert(views.studioPreviewView('ai',items).text.includes('A&amp;B?'));
 await studio.writeStudioDraft('elisha:mpro_poll_draft:'+uid,{items,timer:30});await click('p_prev',uid);
 assert(apiCalls.at(-1).p.text.startsWith('👀 <b>POLL PREVIEW (8 item(s))'));
});
await verify('Destination list source cap of eighteen plus caller DM, selection routes to durable launch',async()=>{
 const view=views.studioDestinationView('poll',Array.from({length:22},(_,i)=>({id:-i-1,title:'Group'})));
 assert.equal(view.reply_markup.inline_keyboard.length,20);assert.equal(view.reply_markup.inline_keyboard.at(-2)[0].callback_data,'mpro:go:poll:dm');
 await click('go:poll:dm',uid);
 assert(queued.some(t=>t.name==='menu_studio_tick'));
 const row=native.prepare('SELECT data FROM menu_studio_sessions').get();assert.equal(JSON.parse(row.data).chatId,uid);
});
await verify('SQLite batch survives requests, sends every poll, scores answers and completes leaderboard',async()=>{
 const items=[{question:'A?',options:['One','Two'],correct_idx:0,explanation:'Because'}, {question:'B?',options:['One','Two'],correct_idx:1,explanation:''}];
 const id=await batch.launchStudioBatch({uid:owner,kind:'ai_quiz',title:'Test',items,chatId:gid,chatTitle:'Group',timer:5,anonymous:false,multiple:false,pin:false});
 await batch.tickStudioBatch({id});let state=await batch.readStudioSession(id);assert.equal(state.sent,1);
 const poll=Object.keys(state.polls)[0];assert(poll);
 await batch.recordStudioPollAnswer({poll_id:poll,user:{id:uid,first_name:'Scholar'},option_ids:[0]});
 const clock=Date.now;Date.now=()=>clock()+10000;
 await batch.tickStudioBatch({id});await batch.tickStudioBatch({id});Date.now=clock;state=await batch.readStudioSession(id);
 assert.equal(state.phase,'done');assert.equal(state.sent,2);
 assert.equal(native.prepare('SELECT correct FROM menu_studio_scores WHERE session_id=?').get(id).correct,1);
 assert(apiCalls.some(c=>c.m==='sendMessage'&&c.p.text.startsWith('🏆 <b>ELISHA QUIZ LEADERBOARD')));
});
await verify('Cancel/reset/timer/privacy/pin callbacks and stop state are effective',async()=>{
 await click('p_tmr',uid);await click('p_anon',uid);await click('p_mul',uid);await click('p_pin',uid);await click('p_clear',uid);
 const d=await studio.readStudioDraft('elisha:mpro_poll_draft:'+uid);assert.equal(d.timer,45);assert(d.anonymous&&d.multiple&&d.auto_pin);assert.deepEqual(d.items,[]);
 await click('ai_topic',uid);await click('wcancel',uid);assert.equal(await kv.get('elisha:mpro_wiz:'+uid),null);
 const id=await batch.launchStudioBatch({uid:91,kind:'poll',title:'Stopped',items:[{question:'Q?',options:['A','B'],correct_idx:null}],chatId:gid,chatTitle:'Group',timer:0});
 assert(await batch.stopStudioBatch(id));await batch.tickStudioBatch({id});assert.equal((await batch.readStudioSession(id)).sent,0);assert.equal((await batch.readStudioSession(id)).phase,'done');
});
await verify('Python Studio card oracles: AI/Poll empty and loaded exact text and keyboard layout',async()=>{
 const cards=JSON.parse(readFileSync('tests/fixtures/menu-studio-cards.json','utf8'));
 for(const card of cards){
  await studio.writeStudioDraft('elisha:mpro_'+(card.kind==='ai'?'ai':'poll')+'_draft:'+uid,card.draft);
  const actual=card.kind==='ai'?await studio.renderExactAiQuizStudio(uid):await studio.renderExactPollStudio(uid);
  assert.deepEqual(actual,{text:card.text,reply_markup:card.reply_markup});
 }
});
await verify('Wizard retry/cancel/expiry and source newquiz handoff rows',async()=>{
 await click('ai_topic',uid);
 assert(await studio.consumeStudioInput({from:{id:uid},chat:{id:uid,type:'private'},text:''}));
 assert.equal(apiCalls.at(-1).p.text,'⚠️ Please type a chapter or topic name (or /cancel).');
 assert(await studio.consumeStudioInput({from:{id:uid},chat:{id:uid,type:'private'},text:'Electrostatics'}));
 assert.equal((await studio.readStudioDraft('elisha:mpro_ai_draft:'+uid)).topic,'Electrostatics');
 await click('p_paste',uid);assert(await studio.consumeStudioInput({from:{id:uid},chat:{id:uid,type:'private'},text:'/cancel'}));
 assert.equal(apiCalls.at(-1).p.text,'❌ Studio input cancelled.');
 await kv.set('elisha:mpro_wiz:'+uid,{step:'ai_topic',ts:0});assert.equal(await studio.consumeStudioInput({from:{id:uid},chat:{id:uid,type:'private'},text:'Expired'}),false);
 const existing={inline_keyboard:[[{text:'Classic',callback_data:'classic'}]]};
 const combined=studio.enhanceNewquizKeyboard(existing);assert.equal(combined.inline_keyboard.length,3);assert.equal(combined.inline_keyboard[1][1].callback_data,'mpro:runs');assert.deepEqual(existing.inline_keyboard,[[{text:'Classic',callback_data:'classic'}]]);
});
await verify('Large drafts persist in SQLite across requests without the SDK KV size ceiling',async()=>{
 const key='elisha:mpro_poll_draft:77', draft={items:Array.from({length:25},()=>({question:'💡'.repeat(295),options:Array(10).fill('💡'.repeat(100)),correct_idx:null,explanation:''}))};
 assert(Buffer.byteLength(JSON.stringify(draft))>65536);
 await studio.writeStudioDraft(key,draft);assert.deepEqual(await studio.readStudioDraft(key),draft);
 assert(native.prepare('SELECT data FROM menu_studio_drafts WHERE key=?').get(key));
});
console.log(`PASS ${count} consolidated Studio workflow groups`);

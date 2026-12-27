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
console.log(`PASS ${groups} Phase 3 group-state integration groups`);

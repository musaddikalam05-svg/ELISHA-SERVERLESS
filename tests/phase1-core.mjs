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
const api=new Proxy({},{get:(_,m)=>async p=>{apiCalls.push({m,p});if(m==='getMe')return {id:700};if(m==='getChatMember')return {status:[33,700].includes(p.user_id)?'administrator':'member',can_change_info:p.user_id===33};return {message_id:1};}});
globalThis.phase1={dsl,sdk:{db,kv,api,tasks:{async enqueue(){}}}};
registerHooks({resolve(s,c,n){
 if(s==='sdk/db')return {url:'data:text/javascript,export const {table,integer,text,real,boolean,json,index,uniqueIndex,primaryKey,sql,eq,and}=globalThis.phase1.dsl',shortCircuit:true};
 if(s==='sdk')return {url:'data:text/javascript,export const {db,kv,api,tasks}=globalThis.phase1.sdk',shortCircuit:true};
 if(c.parentURL?.endsWith('/config.js')&&s==='./tg_api.js')return {url:'data:text/javascript,export const api=globalThis.phase1.sdk.api',shortCircuit:true};
 return n(s,c);
}});
const entry=s=>pathToFileURL(process.cwd()+'/tgcloud/'+s+'.js');
const schema=await import(entry('schema'));
const reference=JSON.parse(readFileSync('docs/phase1-reference.json','utf8'));
for(const [name,table] of Object.entries(reference.tables)){
 const actual=tables.find(t=>t.name===name);assert(actual,name);
 for(const c of table.columns)assert(Object.values(actual.cols).some(a=>a.name===c.name),name+'.'+c.name);
}
for(const [name,model] of Object.entries(reference.models))for(const key of Object.keys(model.fields))assert(Object.values(tables.find(t=>t.name===name).cols).some(c=>c.name===key),name+'.'+key);
console.log('PASS all 113 snapshot tables and 18 model table fields declared');
const owners=await import(entry('lib/config'));
assert.deepEqual(await owners.getOwnerIds(),[8949872235,8735384132]);
assert(await owners.isOwner('8735384132'));
assert(!await owners.isOwner(8533254675));
assert(!await owners.isOwner(true));
values.set('elisha:env_map',{ELISHA_OWNER_ID:'12',OWNER_IDS:'13; 14',ELISHA_OWNER_IDS:'14,15'});
assert.deepEqual(await owners.getOwnerIds(),[12,13,14,15]);
assert.equal(await owners.getPrimaryOwnerId(),12);
assert(!await owners.isOwner(8949872235));
assert(await owners.isSameOrOwner(12,'13'));
assert(!await owners.isSameOrOwner(12,33));
values.delete('elisha:env_map');
assert(await owners.canManageGroupSettings(-1,33));
assert(!await owners.canManageGroupSettings(-1,34));
console.log('PASS Python owner defaults, all four config keys, replacement semantics and RBAC');
const power=await import(entry('lib/power'));
assert(await power.isPowerEnabled());
await power.handlePowerCommand({text:'/power OFF',chat:{id:42,type:'private'},from:{id:42}});
assert(await power.isPowerEnabled());
await power.handlePowerCommand({text:'/power OFF',chat:{id:-1,type:'supergroup'},from:{id:8949872235}});
assert(await power.isPowerEnabled());
await power.handlePowerCommand({text:'/power OFF',chat:{id:8949872235,type:'private'},from:{id:8949872235}});
assert(!await power.isPowerEnabled());
await power.handlePowerCommand({text:'/power ON',chat:{id:8949872235,type:'private'},from:{id:8949872235}});
assert(await power.isPowerEnabled());
console.log('PASS durable master switch defaults ON and only accepts Owner DMs');
const repo=await import(entry('lib/core_repositories'));
const users=new repo.UserRepository(),groups=new repo.GroupRepository(),quizzes=new repo.QuizRepository(),questions=new repo.QuestionRepository(),runs=new repo.QuizRunRepository(),attempts=new repo.QuizAttemptRepository(),responses=new repo.QuestionResponseRepository(),maps=new repo.QuizPollMappingRepository(),access=new repo.QuizManagerAccessRepository(),messages=new repo.BotMessageRepository();
await users.get_or_create(1);
await users.get_or_create(1,{first_name:'User'});
assert.equal((await users.get_by_id(1)).first_name,'User');
assert.equal(await users.get_by_id(999),null);
await groups.create(-1,'Z','supergroup');
assert.equal((await groups.get_by_id(-1)).is_approved,0);
await groups.update_status(-1,{is_approved:true});
assert.equal((await groups.list_approved()).length,1);
await groups.set_mute(-1,true,new Date('2026-01-01T00:00:00Z'));
await groups.set_mute(-1,false);
assert.equal((await groups.get_by_id(-1)).mute_until,null);
const quiz=await quizzes.create('Test');
const question=await questions.create(quiz.id,'2+2','4','5','6','7','A','Add two pairs');
assert.equal((await questions.list_by_quiz(quiz.id)).length,1);
const run=await runs.create(quiz.id,'2026-01-01 00:00:00');
assert.equal((await runs.list_scheduled()).length,1);
assert((await runs.claim_scheduled(run.id,'2026-01-01 00:00:00')));
assert.equal(await runs.claim_scheduled(run.id,'2026-01-01 00:00:00'),null);
const attempt=await attempts.create(run.id,1,1);
await attempts.update_progress(attempt.id,{score:0,correct_answers:0});
await responses.create(attempt.id,question.id,'A',true);
await assert.rejects(responses.create(attempt.id,question.id,'B',false),/UNIQUE/);
await assert.rejects(attempts.create(run.id,1),/UNIQUE/);
await access.set_access(1,-1,true);assert(await access.is_enabled(1,-1));await access.set_access(1,-1,false);assert(!await access.is_enabled(1,-1));await access.delete_for_user_group(1,-1);assert.equal(await access.get(1,-1),null);
const poll=await maps.create(run.id,question.id,'poll1');
assert(poll.id);assert.equal((await maps.get_by_poll_id('poll1')).id,poll.id);
await messages.create(-1,9,'Group','Original');await messages.create(-1,9,'Group','Changed');
assert.equal((await messages.get_by_chat(-1)).length,1);
assert.equal((await messages.get_by_chat(-1))[0].text,'Original');
const msg=(await messages.get_by_chat(-1))[0];assert(await messages.delete_record(msg.id));assert.equal(await messages.delete_record(msg.id),null);
console.log('PASS ten repositories against actual SQLite, null cases, uniqueness and atomic run claims');
writeFileSync('/tmp/elisha-phase1-schema.json',JSON.stringify(tables));
writeFileSync('/tmp/elisha-phase1-schema-info.json',JSON.stringify(tables.map(t=>({name:t.name,columns:native.prepare('PRAGMA table_info("'+t.name+'")').all(),indexes:native.prepare('PRAGMA index_list("'+t.name+'")').all().map(i=>({name:i.name,unique:!!i.unique,columns:native.prepare('PRAGMA index_info("'+i.name+'")').all().map(c=>c.name)}))}))));
// Check source secondary indexes by columns and uniqueness, not incidental names.
for(const [name,table] of Object.entries(reference.tables)){
 const actual=native.prepare('PRAGMA index_list("'+name+'")').all().map(i=>({unique:!!i.unique,columns:native.prepare('PRAGMA index_info("'+i.name+'")').all().map(c=>c.name)}));
 for(const idx of table.indexes)assert(actual.some(a=>a.unique===idx.unique && JSON.stringify(a.columns)===JSON.stringify(idx.columns)),name+' '+idx.name);
}
console.log('PASS every source index column set and uniqueness represented');
await assert.rejects(maps.create(run.id,question.id,'poll2'),/UNIQUE/);
console.log('PASS native poll uniqueness per run and question');
const {createHash}=await import('node:crypto');
const {questionHash,sha256Text}=await import(entry('lib/question_hash'));
for(const text of ['', 'abc', 'λ² Biology हिन्दी', 'x'.repeat(200)])assert.equal(sha256Text(text),createHash('sha256').update(text).digest('hex'));
const qpayload='what is 2 + 2?|4|5|6|7|A';
assert.equal(questionHash('  What is 2 + 2? ',['4','5','6','7'],'a'),createHash('sha256').update(qpayload).digest('hex'));
console.log('PASS Python-compatible question content IDs, scientific text and whitespace normalization');
for(const [name,model] of Object.entries(reference.models)){
 const actual=tables.find(t=>t.name===name);
 for(const [column,meta] of Object.entries(model.fields)){
  const field=Object.values(actual.cols).find(c=>c.name===column);
  const def=meta.kwargs.default;
  if(def==='datetime.utcnow' || meta.kwargs.server_default==='func.now()') {
    assert(/CURRENT_TIMESTAMP|unixepoch/.test(field.flags.default?.sql || ''),name+'.'+column);
  } else if(def && def!=='None') {
    const expected=def==='True'?true:def==='False'?false:def.startsWith("'")?def.slice(1,-1):Number(def);
    if(typeof expected==='boolean')assert.equal(Boolean(field.flags.default),expected,name+'.'+column);
    else assert.equal(field.flags.default,expected,name+'.'+column);
  } else if(!meta.kwargs.server_default)assert(!Object.hasOwn(field.flags,'default'),name+'.'+column+' must not invent a default');
  if(meta.kwargs.nullable==='True')assert(!field.flags.notnull,name+'.'+column+' nullable');
  if(meta.kwargs.nullable==='False' && !field.flags.pk)assert(field.flags.notnull,name+'.'+column+' required');
 }
}
console.log('PASS defaults and explicit nullability for all 18 Python ORM models');

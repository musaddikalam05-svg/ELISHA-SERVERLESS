import assert from 'node:assert/strict';
import {registerHooks} from 'node:module';
import {pathToFileURL} from 'node:url';
import {readFileSync} from 'node:fs';
const store=new Map(),sql=[],queue=[];
const sdk={
 kv:{async add(k,v){if(store.has(k))return false;store.set(k,structuredClone(v));return true;}},
 db:{async run(query,params){sql.push({query,params});return {rowsAffected:queue.length?queue.shift():1};}},
 EndpointError:class extends Error{}
};
globalThis.legacySdk=sdk;
registerHooks({resolve(s,c,n){
 if(c.parentURL?.endsWith('/legacy_import.js')&&s==='sdk')return {url:'data:text/javascript,export const {kv,db,EndpointError}=globalThis.legacySdk',shortCircuit:true};
 if(c.parentURL?.endsWith('/legacy_import.js')&&s==='./config.js')return {url:'data:text/javascript,export const PRIMARY_OWNER_ID=8949872235',shortCircuit:true};
 return n(s,c);
}});
const {importLegacyUsers:run}=await import(pathToFileURL(process.cwd()+'/tgcloud/lib/legacy_import.js'));
const owner=8949872235;
await assert.rejects(run(42,'POST',{entries:[]}),/Owner/);
assert.equal((await run(owner,'GET',{})).ok,false);
assert.equal((await run(owner,'POST',{entries:Array(51).fill({})})).ok,false);
assert.equal((await run(owner,'POST',{entries:[{kind:'profile',record:{user_id:42,updated_at:0}}]})).ok,false);
console.log('PASS primary Owner guard, POST, batch bounds and source timestamps');
const entry={kind:'profile',record:{user_id:'42',first_name:'Old Scholar',app_points:999,streak_days:12,updated_at:1700000000}};
queue.push(1,0);
assert.equal((await run(owner,'POST',{entries:[entry]})).applied,1);
assert.equal((await run(owner,'POST',{entries:[entry]})).skipped,1);
assert.equal(sql[0].params[':user_id'],42);
assert(sql[0].query.includes('WHERE miniapp_users.updated_at < excluded.updated_at'));
assert(!sql[0].query.includes('has_pass'));
console.log('PASS numeric IDs, partial field upsert and atomic source-time comparison');
const stats={kind:'stats',record:{user_id:42,value:{total:100,correct:80,bySubj:{}}}};
assert.equal((await run(owner,'POST',{entries:[stats]})).applied,1);
stats.record.value.total=500;
assert.equal((await run(owner,'POST',{entries:[stats]})).skipped,1);
assert.equal(store.get('elisha:ma_ans_stats:42').total,100);
console.log('PASS existing live stats preserved on repeated import');
const rec={session_id:'legacy_42_1',user_id:42,status:'finished',payload_json:'{"question_ids":[1,2],"correct_count":1}',updated_at:1700000000};
await run(owner,'POST',{entries:[{kind:'session',record:rec},{kind:'saved',record:{user_id:42,question_id:9,created_at:1700000000}}]});
assert(sql.at(-2).query.includes('AND miniapp_sessions.user_id=excluded.user_id'));
assert(sql.at(-1).query.includes('DO NOTHING'));
console.log('PASS session ownership and saved-question idempotence');
const api=readFileSync('tgcloud/endpoints/api.js','utf8');
assert(api.indexOf('return importLegacyUsers(')<api.indexOf('let profile ='));
assert(api.includes('COUNT(*) AS count FROM miniapp_saved_questions'));
assert(api.includes("cache.get('miniapp:qb_summary')"));
console.log('PASS import bypasses profile creation, bootstrap count and summary cache contracts');

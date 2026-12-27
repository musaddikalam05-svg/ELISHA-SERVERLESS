import assert from 'node:assert/strict';
import { registerHooks } from 'node:module';
import { pathToFileURL } from 'node:url';
import { isDeepStrictEqual } from 'node:util';
import { readFileSync, writeFileSync } from 'node:fs';
import { createHmac } from 'node:crypto';
const entry = s=>pathToFileURL(process.cwd()+'/tgcloud/'+s+'.js').href;
const store=new Map(), logs=[], map=new Map(), pwCalls=[];
let now=Date.now(); Date.now=()=>now;
const owner=8949872235,student=42, outsider=95,group=-100777;
const kv={
 async get(k){assert.match(k,/^[A-Za-z0-9_:.\/-]{1,128}$/); const r=store.get(k);return !r||r.exp<now?null:structuredClone(r.v)},
 async set(k,v,opts={}){assert(Buffer.byteLength(JSON.stringify(v))<=65536,'KV size '+k);store.set(k,{v:structuredClone(v),exp:opts.ttl?now+opts.ttl*1000:Infinity});return true},
 async delete(k){return store.delete(k)},
 async compareAndSwap(k,o,v,opts){const old=await this.get(k); if(!isDeepStrictEqual(old,o))return {ok:false,value:old}; await this.set(k,v,opts);return {ok:true,value:v}},
 async add(k,v,opts){return (await this.compareAndSwap(k,null,v,opts)).ok},
 async incr(k,n,opts){const val=(await this.get(k)||0)+n;await this.set(k,val,opts);return val}
};
const mockRows=(table)=>map.get(table)??[];
const bank=[{id:11,question_text:'2+2?',option_a:'4',option_b:'10',option_c:'3',option_d:'7',correct_option:'A',subject:'Physics',chapter:'Units',explanation:'Add two pairs.'}];
function query(table){
  let pred=()=>true,v,conf,count=Infinity,mode;
  return {from(t){table=t;return this},where(w){pred=w;return this},limit(n){count=n;return this},orderBy(){return this},values(x){v=x;mode='insert';return this},set(x){v=x;mode='set';return this},onConflictDoUpdate(x){conf=x;return this},
  async all(){return structuredClone(mockRows(table.tableName).filter(pred).slice(0,count))},
  async get(){return (await this.all())[0]??null},
  async run(){const a=mockRows(table.tableName);for(const k of Object.keys(v))assert(k in table,'Unknown field '+k+' in '+table.tableName);
   if(mode==='insert'){const old=conf&&a.find(r=>[conf.target].flat().every(c=>r[c.key]===v[c.key]));if(old)Object.assign(old,conf.set);else a.push(structuredClone(v))}
   else for(const r of a.filter(pred))Object.assign(r,v);
   map.set(table.tableName,a);return true}
}}
const db={insert:query,select:query,update:query,delete:query,
 async all(sql){if(sql.includes('FROM question_bank'))return sql.includes('GROUP BY')?[{subject:'Physics',chapter:'Units',cnt:1,q_cnt:1,ch_cnt:1}]:bank;return []},
 async get(sql){return sql.includes('COUNT(')?{total:1,c:2,n:1}:sql.includes('question_bank')?bank[0]:null},
 async run(){return true}};
let rejectNotice=false;
const api=new Proxy({},{get(_,m){return async (p={})=>{
 if (rejectNotice && m==='sendMessage') throw new Error('notification refused');
 logs.push({m,p});
 if(m==='getChatMember')return {status:[33,owner].includes(p.user_id)?'administrator':'member'};
 if(m==='getMe')return {id:1234};
 if(m==='getUserProfilePhotos')return {photos:[[{file_id:'no'}]]};
 if(m==='getFileContent')return readFileSync('../scratch/'+p+'.jpg');
 if(m==='sendMessage')return {message_id:logs.length};
 return true
}}});
const fetch=async(url,init)=>{
 pwCalls.push(url);
 assert(url.startsWith('https://api.penpencil.co/'));
 const data=url.includes('oauth')?{access_token:'abc'.repeat(16)}:url.includes('batches')?[{name:'Yakeen 2.0',_id:'b'}]:{firstName:'Test'};
 return {ok:true,json:async()=>({data})}
};
globalThis.mock={api,db,kv,cache:kv,fetch,tasks:{async enqueue(){}}};
const modules={
 'sdk':'export const {db,api,kv,tasks,cache,fetch}=globalThis.mock;export class EndpointError extends Error{};export class InputFile{constructor(a,b){this.bytes=a;this.name=b}}',
 'sdk/db':`const col=()=>({default(){return this},notNull(){return this},primaryKey(){return this},on(){return this},unique(){return this},constraint(){return this}});
 export const table=(n,v)=>({tableName:n,...Object.fromEntries(Object.keys(v).map(key=>[key,{key}]))}),integer=col,text=col,real=col,boolean=col,json=col,index=col,uniqueIndex=col,sql=(strings,...values)=>({sql:String.raw({raw:strings},...values)}),primaryKey=col,eq=(c,v)=>r=>r[c.key]===v,and=(...preds)=>r=>preds.every(p=>p(r)),desc=col,asc=col,lt=col;`
};
registerHooks({resolve(s,c,n){return Object.hasOwn(modules,s)?{url:'data:text/javascript,'+encodeURIComponent(modules[s]),shortCircuit:true}:n(s,c)}});
const {default:apiRoute}=await import(entry('endpoints/api'));
const {default:cb}=await import(entry('handlers/callback_query'));
const {default:cm}=await import(entry('handlers/chat_member'));
const {checkGroupMessageGuards:guard}=await import(entry('lib/moderation'));
const {getLiveCfg}=await import(entry('lib/deep_p1_settings_live'));
const {setGroupSetting}=await import(entry('lib/config'));
const ctx=id=>({initData:{user:{id,first_name:'Test'}}});
const call=(route,body=null,id=student,method=body?'POST':'GET',query={})=>apiRoute({route,body:body||{},method,query},ctx(id));
const good=async(...args)=>{const result=await call(...args);assert.equal(result?.ok,true,args[0]+': '+result?.error);return result};
const click=(data,id=owner)=>cb({from:{id},data,id:'c1',message:{chat:{id:group,type:'supergroup'},message_id:2}});
const msg=(id,extra={})=>({chat:{id:group,type:'supergroup'},from:{id,first_name:'Test'},message_id:123,text:'Hi',...extra});
const photo=(name='qr320')=>({photo:[{file_id:name,file_unique_id:name}]});
const verify=async(label,f)=>{await f();console.log('PASS',label)};
const {renderMoreSettingsPage}=await import(entry('lib/settings_ui'));
const {getGroupSettingsMap}=await import(entry('lib/config'));
await verify('every More Settings page renders valid callback payloads',async()=>{
 for(const page of ['home','media','alpha','adult','length','tags','forwards','delete','channel','checks','topic','words','blocks','commands','magic','admin','log','permissions','members','stickers']) {
  const card=await renderMoreSettingsPage(group,page);
  assert(card.text && card.reply_markup.inline_keyboard.length);
  for(const b of card.reply_markup.inline_keyboard.flat())if(b.callback_data)assert(Buffer.byteLength(b.callback_data)<=64,b.callback_data);
 }
 const checks=await renderMoreSettingsPage(group,'checks');
 assert(checks.reply_markup.inline_keyboard.flat().some(b=>b.callback_data.endsWith('input:must_join_channel')));
});
await verify('media punishment and duration persist and enforce, off bypasses',async()=>{
 await setGroupSetting(group,'media_photo','0');
 await click('adv:'+group+':pun:media_photo');
 assert.equal((await getGroupSettingsMap(group)).pun_media_photo,'warn');
 await click('adv:'+group+':pun:media_photo');
 await click('adv:'+group+':pun:media_photo');
 await click('adv:'+group+':dur:media_photo');
 assert.equal((await getGroupSettingsMap(group)).dur_media_photo,'60');
 logs.length=0;
 assert(await guard(msg(student,{photo:[{}]})));
 assert.equal(logs.find(l=>l.m==='restrictChatMember').p.until_date,Math.floor(now/1000)+3600);
 assert(logs.some(l=>l.m==='sendMessage'&&l.p.text.includes('member muted')));
 await setGroupSetting(group,'pun_media_photo','off');
 assert.equal(await guard(msg(student,{photo:[{}]})),false);
 await setGroupSetting(group,'media_photo','1');
});
await verify('saved link category switches enforce on edits and regular updates',async()=>{
 await setGroupSetting(group,'block_links','1');
 await kv.set('elisha:ltr_v100:chat:'+group,{youtube:true,website:false,google_drive:true});
 assert.equal(await guard(msg(student,{text:'https://youtube.com/watch?v=abc'})),false);
 assert.equal(await guard(msg(student,{text:'https://drive.google.com/file/x'})),false);
 logs.length=0;
 assert(await guard(msg(student,{text:'https://example.com'}),true));
 assert(logs.some(l=>l.m==='sendMessage'&&l.p.text.includes('Link Restriction Triggered')));
});
await verify('hidden text mentions enforce and moderation log is delivered',async()=>{
 await setGroupSetting(group,'block_links','0');
 await setGroupSetting(group,'max_mentions','1');
 await setGroupSetting(group,'log_channel','-10099');
 logs.length=0;
 assert(await guard(msg(student,{text:'A B',entities:[{type:'text_mention',offset:0,length:1,user:{id:1}},{type:'text_mention',offset:2,length:1,user:{id:2}}]})));
 assert(logs.some(l=>l.m==='sendMessage'&&l.p.chat_id===-10099));
});
await verify('group guard runs before tracking and normal message wizards',async()=>{
 const text=readFileSync('tgcloud/handlers/message.js','utf8');
 assert(text.indexOf('if (!isPrivate && await checkGroupMessageGuards(msg))')<text.indexOf('  await upsertUserAndGroup(msg);'));
 assert.equal((text.match(/await checkGroupMessageGuards\(msg\)/g)||[]).length,1);
});

await verify('notification errors propagate instead of reporting success',async()=>{
 await setGroupSetting(group,'max_mentions','0');
 await setGroupSetting(group,'log_channel','');
 await setGroupSetting(group,'media_photo','0');
 await setGroupSetting(group,'pun_media_photo','delete');
 now+=16000;
 rejectNotice=true;
 await assert.rejects(guard(msg(student,{photo:[{}]})),/notification refused/);
 rejectNotice=false;
});

await verify('master power stops real message, callback and scheduled dispatch and recovers by Owner DM',async()=>{
 const {default:message}=await import(entry('handlers/message'));
 const {default:tick}=await import(entry('tasks/scheduler_tick'));
 await kv.set('elisha:master_power',false);
 logs.length=0;
 await message(msg(student,{text:'/help'}));
 await click('adv:'+group+':page:home');
 await tick();
 assert.equal(logs.length,0);
 await message({text:'/power ON',chat:{id:owner,type:'private'},from:{id:owner}});
 assert.equal(await kv.get('elisha:master_power'),true);
 assert(logs.some(l=>l.m==='sendMessage'&&l.p.text==='Power is ON.'));
});
await verify('Python root dispatch keeps give silent and acknowledges inert announcement buttons',async()=>{
 const {default:message}=await import(entry('handlers/message'));
 logs.length=0;
 await message({text:'/give 10',chat:{id:student,type:'private'},from:{id:student}});
 assert(!logs.some(l=>l.m==='sendMessage'));
 await click('elisha_inert_yakeen');
 assert(logs.some(l=>l.m==='answerCallbackQuery'));
 const source=readFileSync('tgcloud/handlers/message.js','utf8');
 assert(!source.includes("['qbstats', 'aibank', 'livequestions']"));
});
await verify('QR callback records Owner lock and rejects lower-role mutation before persistence',async()=>{
 await setGroupSetting(group,'block_qr','0');
 await click('qr_settings:'+group+':toggle');
 assert.equal((await getGroupSettingsMap(group)).block_qr,'1');
 logs.length=0;
 await click('qr_settings:'+group+':toggle',student);
 assert.equal((await getGroupSettingsMap(group)).block_qr,'1');
 assert(logs.some(l=>l.m==='answerCallbackQuery'&&l.p.show_alert));
});
const {tryConsumePhase4Wizard}=await import(entry('lib/phase4_studios'));
const {tryConsumeDeepP1Wizard}=await import(entry('lib/deep_p1_settings_live'));
await verify('Quiet-time and deep-settings member inputs silently stop before mutation',async()=>{
 await kv.set('elisha:qm_time_wiz:'+student,{targetChatId:group,mode:'night'});
 logs.length=0;
 assert.equal(await tryConsumePhase4Wizard({from:{id:student},chat:{id:student,type:'private'},text:'23:00 - 06:00'}),true);
 assert.equal(await kv.get('elisha:qm_time_wiz:'+student),null);
 assert(!logs.some(l=>l.m==='sendMessage'));
 await kv.set('elisha:dp1_wiz:'+student,{gid:group,kind:'edit_rules'});
 assert.equal(await tryConsumeDeepP1Wizard({from:{id:student},chat:{id:student,type:'private'},text:'New rules'}),true);
 assert.equal(await kv.get('elisha:dp1_wiz:'+student),null);
 assert(!logs.some(l=>l.m==='sendMessage'));
});
await verify('Night/Class mutations reject members at callback entry',async()=>{
 for(const prefix of ['nightmode_detail','daymode_detail','nightmode_admins','daymode_admins','nightmode_custom','daymode_custom','emergency_mute_action','total_silence_action']){
  logs.length=0;await click(prefix+':'+group+':toggle',student);
  assert(logs.some(l=>l.m==='answerCallbackQuery'&&l.p.show_alert));
  assert(!logs.some(l=>l.m==='editMessageText'||l.m==='sendMessage'));
 }
});
await verify('Advanced and Chatty member callbacks deny before mutation',async()=>{
 for(const data of ['adv:'+group+':tog:block_links:checks','adv:'+group+':perm:permission_messages','chatty_action:'+group+':text','chatty_action:'+group+':roastmode','chatty_action:'+group+':jumpin']){
  const before=structuredClone(await getGroupSettingsMap(group));logs.length=0;
  await click(data,student);
  assert.deepEqual(await getGroupSettingsMap(group),before);
  assert(logs.some(l=>l.m==='answerCallbackQuery'&&l.p.show_alert));
 }
});
const {tryConsumeUiCloneP4Wizard}=await import(entry('lib/ui_clone_p4_help_ui'));
await verify('Group UI callback and pending input require Owner private chat',async()=>{
 logs.length=0;
 await click('egui:'+group+':edit:welcome_text');
 assert(logs.some(l=>l.m==='answerCallbackQuery'&&l.p.text==='Owner-only control'&&l.p.show_alert));
 await kv.set('elisha:ui_wiz:'+student,{chatId:group,slot:'welcome_text'});
 logs.length=0;
 assert.equal(await tryConsumeUiCloneP4Wizard({from:{id:student},chat:{id:student,type:'private'},text:'unauthorized'}),false);
 assert.equal(logs.length,0);
 assert.equal(await tryConsumeUiCloneP4Wizard({from:{id:owner},chat:{id:group,type:'supergroup'},text:'wrong chat'}),false);
});

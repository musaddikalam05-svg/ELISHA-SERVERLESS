import { db, kv, EndpointError } from 'sdk';
import { PRIMARY_OWNER_ID } from './config.js';

const columns = {
  profile: ['user_id','username','first_name','last_name','daily_goal','theme','has_pass','pass_expires_at','is_locked','app_points','streak_days','best_streak','selected_avatar','custom_display_name','updated_at'],
  bot_user: ['id','username','first_name','last_name','points','correct_count','attempt_count','updated_at'],
  session: ['session_id','user_id','status','payload_json','updated_at'],
  saved: ['user_id','question_id','created_at']
};
const tables={profile:'miniapp_users',bot_user:'users',session:'miniapp_sessions',saved:'miniapp_saved_questions'};
const id = x => Number.isSafeInteger(Number(x)) && Number(x)>0;
export function validateLegacyEntry(entry) {
  if(!entry || !['profile','bot_user','session','saved','stats','plan','tracker'].includes(entry.kind))throw new Error('Unknown legacy record kind.');
  const r=entry.record;
  if(!r || typeof r!=='object' || !id(r.user_id ?? r.id))throw new Error('Invalid numeric Telegram user ID.');
  if(columns[entry.kind]) {
    if(entry.kind==='saved' && !id(r.question_id))throw new Error('Invalid saved question ID.');
    if(entry.kind==='session' && (typeof r.session_id!=='string'||r.session_id.length>100||!r.session_id))throw new Error('Invalid session ID.');
    if(entry.kind!=='saved' && (!Number.isFinite(Number(r.updated_at)) || Number(r.updated_at)<=0 || Number(r.updated_at)>Date.now()/1000+300))throw new Error('Record needs a valid source timestamp.');
    if(entry.kind==='session') {
      const payload=JSON.parse(r.payload_json);
      if(!payload || typeof payload!=='object'||Array.isArray(payload))throw new Error('Invalid session payload.');
    }
  } else if(!r.value || typeof r.value!=='object')throw new Error('Invalid legacy state.');
  if(entry.kind==='plan' && !Array.isArray(r.value.tasks))throw new Error('Study plan requires tasks.');
  if(entry.kind==='tracker' && (!Array.isArray(r.value.plans)||typeof r.value.active!=='string'))throw new Error('Tracker requires plans and active ID.');
  return entry;
}
export async function importLegacyUsers(uid, method, body) {
  if(uid!==PRIMARY_OWNER_ID)throw new EndpointError('Owner access required',{code:'FORBIDDEN'});
  if(method!=='POST')return {ok:false,error:'POST required.'};
  if(!Array.isArray(body.entries)||body.entries.length>50||JSON.stringify(body).length>60000)return {ok:false,error:'Send up to 50 records and 60,000 JSON characters per batch.'};
  let entries;
  try {entries=body.entries.map(validateLegacyEntry);}
  catch(error){return {ok:false,error:error.message};}
  const result={ok:true,applied:0,skipped:0,results:[]};
  for(const {kind,record:r} of entries) {
    const uid=Number(r.user_id ?? r.id);
    let changed=false;
    if(['stats','plan','tracker'].includes(kind)) {
      const key=({stats:'elisha:ma_ans_stats:',plan:'elisha:study_plan:',tracker:'elisha:tracker55:'})[kind]+uid;
      // Existing live KV data has no reliable modification time. Never replace it.
      changed=await kv.add(key,r.value);
    } else {
      const allowed=columns[kind];
      const fields=allowed.filter(k=>Object.hasOwn(r,k));
      const params=Object.fromEntries(fields.map(k=>[':'+k,(k==='user_id'||k==='id')?uid:typeof r[k]==='boolean'?Number(r[k]):r[k]]));
      const conflict=kind==='session'?'session_id':kind==='saved'?'user_id,question_id':kind==='bot_user'?'id':'user_id';
      const update=fields.filter(k=>!conflict.split(',').includes(k)).map(k=>k+'=excluded.'+k).join(',');
      const sql='INSERT INTO '+tables[kind]+' ('+fields.join(',')+') VALUES ('+fields.map(k=>':'+k).join(',')+') ON CONFLICT('+conflict+') '+
        (kind==='saved'?'DO NOTHING':'DO UPDATE SET '+update+' WHERE '+tables[kind]+'.updated_at < excluded.updated_at'+(kind==='session'?' AND '+tables[kind]+'.user_id=excluded.user_id':''));
      const response=await db.run(sql,params);
      changed=Number(response.rowsAffected)>0;
    }
    result[changed?'applied':'skipped']++;
    result.results.push({kind,user_id:uid,status:changed?'applied':'preserved'});
  }
  return result;
}

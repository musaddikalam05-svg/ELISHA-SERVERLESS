import {db} from 'sdk';
const SEED={"-999999999":false,"-1004498879766":{"text":true,"groupchatty":false,"ultraflirtmode":false,"jumpin":true,"flirtmode":true,"roastmode":false,"jumpinnudge":false,"jumpin_nudge":false},"-1004424008724":{"text":true,"voice":false,"jumpin_nudge":false,"groupchatty":false,"flirtmode":true,"ultraflirtmode":false,"roastmode":false,"jumpin":false,"jumpinnudge":false},"-1004330276886":{"text":false,"voice":false},"-1004360764494":{"groupchatty":false,"roastmode":false,"flirtmode":false,"ultraflirtmode":true,"text":true,"jumpinnudge":true},"-1004417352247":{"text":true,"groupchatty":false,"roastmode":false,"flirtmode":true,"ultraflirtmode":false,"jumpinnudge":false,"jumpin_nudge":false,"jumpin":false}};
export const MODE_DEFAULTS={groupchatty:false,roastmode:false,flirtmode:false,ultraflirtmode:false,jumpin:false,jumpinnudge:false,jumpin_nudge:false};
const styles=['ultraflirtmode','flirtmode','roastmode','groupchatty'];
const truth=v=>Array.isArray(v)?v.length>0:v&&typeof v==='object'?Object.keys(v).length>0:Boolean(v);
export function normalizeGroupAiModes(raw){
 if(typeof raw==='boolean')raw={text:raw};
 if(!raw||typeof raw!=='object'||Array.isArray(raw))raw={};
 const result={...MODE_DEFAULTS,text:truth(Object.hasOwn(raw,'text')?raw.text:raw.enabled??false)};
 for(const k of Object.keys(MODE_DEFAULTS))result[k]=truth(raw[k]??MODE_DEFAULTS[k]);
 const active=styles.find(k=>result[k]);for(const k of styles)result[k]=k===active;
 return result;
}
export async function getGroupAiModes(gid){
 const row=await db.get('SELECT data FROM group_ai_modes WHERE group_id=:gid',{':gid':gid});
 return normalizeGroupAiModes(row?JSON.parse(row.data):SEED[String(gid)]);
}
export async function setGroupAiMode(gid,mode,enabled){
 if(mode!=='text'&&!Object.hasOwn(MODE_DEFAULTS,mode))throw new Error(`Unknown Group AI mode: ${mode}`);
 const current=await getGroupAiModes(gid),patch={};
 if(styles.includes(mode))for(const key of styles)patch[key]=false;
 patch[mode]=Boolean(enabled);if(mode!=='text'&&enabled)patch.text=true;
 await db.run(`INSERT INTO group_ai_modes(group_id,data) VALUES (:gid,:initial)
 ON CONFLICT(group_id) DO UPDATE SET data=json_patch(group_ai_modes.data,:patch)`,{':gid':gid,':initial':JSON.stringify({...current,...patch}),':patch':JSON.stringify(patch)});
 return getGroupAiModes(gid);
}
export async function toggleGroupAiMode(gid,mode){const current=await getGroupAiModes(gid);return setGroupAiMode(gid,mode,!current[mode]);}
export const groupAiPersonality=modes=>styles.find(k=>modes[k])||'neutral';

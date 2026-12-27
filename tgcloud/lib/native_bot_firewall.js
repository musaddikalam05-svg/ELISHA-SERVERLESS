import {db,kv} from 'sdk';
import {api} from './tg_api.js';
import {getModeBool,getModeFlag} from './native_modes_settings.js';
import {sha256Text} from './question_hash.js';
import {askElishaAi} from './ai_client.js';
const stateKey=(cid,tid)=>`elisha:native_b2b:${cid}:${tid}`;
async function blocked(reason){await db.run("INSERT INTO native_control_counters(key,value) VALUES ('b2b_blocked',1) ON CONFLICT(key) DO UPDATE SET value=value+1");return [false,reason];}
export async function evaluateNativeBotMessage(cid,tid,botId,username,text){
 if(!await getModeBool('bot2bot_shield'))return [false,'shield_off'];
 const rows=await db.all('SELECT bot_identifier FROM bot2bot_whitelist'),ids=new Set(rows.map(r=>r.bot_identifier));
 if(ids.size&&!ids.has(String(username||'').replace(/^@+/,'').toLowerCase())&&!ids.has(String(botId)))return blocked('not_in_whitelist');
 const max=Math.max(1,Math.min(5,Number(await getModeFlag('bot2bot_max_turns')||2))),cooldown=Math.max(15,Number(await getModeFlag('bot2bot_cooldown_sec')||60));
 const normalized=String(text||'').trim().toLowerCase().replace(/\s+/g,' '),hash=sha256Text(normalized).slice(0,16),now=Date.now()/1000,key=stateKey(cid,tid);
 for(let attempt=0;attempt<8;attempt++){
  const old=await kv.get(key),state=old?JSON.parse(JSON.stringify(old)):{turns:0,cooldown:0,recent:{}};
  if(now<state.cooldown)return blocked('circuit_breaker_cooldown');
  if(!normalized)return [false,'empty_bot_text'];
  if(now-Number(state.recent[hash]||0)<60)return blocked('duplicate_loop_blocked');
  state.recent[hash]=now;state.turns++;
  for(const [h,at] of Object.entries(state.recent))if(now-at>=60)delete state.recent[h];
  const exceeded=state.turns>max;if(exceeded){state.cooldown=now+cooldown;state.turns=0;}
  const result=await kv.compareAndSwap(key,old,state,{ttl:Math.max(120,cooldown+60)});
  if(result.ok)return exceeded?blocked(`max_consecutive_turns(${max})_cooldown_${cooldown}s`):[true,'ok'];
 }
 throw new Error('Bot-to-Bot state contention');
}
export async function handleNativeBotTraffic(msg){
 if(!msg.from||!['group','supergroup'].includes(msg.chat?.type))return false;
 const key=stateKey(msg.chat.id,msg.message_thread_id||0);
 if(!msg.from.is_bot){
  for(let attempt=0;attempt<8;attempt++){const old=await kv.get(key).catch(()=>null);if(!old)return false;const next={...old,turns:0};if((await kv.compareAndSwap(key,old,next,{ttl:Math.max(120,Math.ceil(Number(old.cooldown||0)-Date.now()/1000)+60)})).ok)return false;}
  return false;
 }
 const me=await api.getMe(),username=String(me.username||''),text=String(msg.text||msg.caption||'').trim();
 if(!username||!text.toLowerCase().includes('@'+username.toLowerCase()))return false;
 const [allowed]=await evaluateNativeBotMessage(msg.chat.id,msg.message_thread_id||0,msg.from.id,msg.from.username,text);if(!allowed)return true;
 const question=text.replace(new RegExp('@'+username.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')+'\\b','gi'),'').trim();
 if(!question)return true;
 try{const answer=await askElishaAi({chatId:msg.chat.id,userName:msg.from.first_name||'Bot',prompt:question,mode:'group',systemPromptOverride:'You are Elisha. Reply concisely in 1-2 sentences in Roman Hinglish/English. Never trigger loops.'});const cleaned=String(answer?.text||'').replace(/[\u0900-\u097f]+/g,'').trim();if(cleaned)await api.sendMessage({chat_id:msg.chat.id,text:Array.from(cleaned).slice(0,1200).join(''),reply_to_message_id:msg.message_id});}catch{}
 return true;
}

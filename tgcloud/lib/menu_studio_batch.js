import {db,tasks} from 'sdk';
import {api} from './tg_api.js';
import {logProLaunch} from './menu_telemetry.js';
const escape=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#x27;');
const roundEven=n=>{const floor=Math.floor(n);return n-floor===0.5?floor+floor%2:Math.round(n);};
const cut=(s,n)=>Array.from(String(s)).slice(0,n).join('');
const save=async s=>db.run('INSERT INTO menu_studio_sessions(id,data) VALUES (:id,:data) ON CONFLICT(id) DO UPDATE SET data=excluded.data',{':id':s.id,':data':JSON.stringify(s)});
export async function readStudioSession(id){const row=await db.get('SELECT data FROM menu_studio_sessions WHERE id=:id',{':id':id});return row?JSON.parse(row.data):null;}
const stopMarkup=id=>({inline_keyboard:[[{text:'🛑 Stop Live Batch',callback_data:`mpro:stop:${id}`}]]});
export async function launchStudioBatch(input){
 const s={...input,id:`mpro_${Math.floor(Date.now()/1000)}_${input.uid}`,index:0,sent:0,stopped:false,phase:'send',polls:{}};
 s.quiz=s.items.some(it=>it.correct_idx!==null);
 const msg=await api.sendMessage({chat_id:s.uid,text:`🚀 <b>Launching ${escape(s.title)}</b>\n📍 <b>Target:</b> ${escape(s.chatTitle)}\n📊 <b>Items:</b> 0 / ${s.items.length}  |  ⏱️ <b>Timer:</b> ${s.timer}s`,parse_mode:'HTML',reply_markup:s.items.length>1?stopMarkup(s.id):null});s.statusId=msg.message_id;
 await save(s);
 if(s.items.length>1&&s.quiz){
  try{const msg=await api.sendMessage({chat_id:s.chatId,text:`🎓 <b>ELISHA LIVE QUIZ SESSION</b>\n━━━━━━━━━━━━━━━━━━\n📖 <b>${escape(s.title)}</b>\n📝 <b>Questions:</b> <code>${s.items.length}</code>  |  ⏱️ <b>Timer:</b> <code>${s.timer}s / Q</code>\n<blockquote>⚡ Get ready! Polls are starting now — live leaderboard will post at the end.</blockquote>`,parse_mode:'HTML'});if(s.pin)await api.pinChatMessage({chat_id:s.chatId,message_id:msg.message_id,disable_notification:true});}catch{}
 }
 await tasks.enqueue('menu_studio_tick',{id:s.id},{delay:s.items.length>1&&s.quiz?3:0});return s.id;
}
export async function stopStudioBatch(id){const s=await readStudioSession(id);if(!s||s.phase==='done')return false;s.stopped=true;await save(s);return true;}
export async function tickStudioBatch({id}){
 const s=await readStudioSession(id);if(!s||s.phase==='done')return;
 if(s.phase==='send' && s.waitUntil>Date.now() && !s.stopped){await tasks.enqueue('menu_studio_tick',{id},{delay:1});return;}
 if(s.phase==='send'&&!s.stopped&&s.index<s.items.length){
  const it=s.items[s.index],quiz=it.correct_idx!==null;
  const p={chat_id:s.chatId,question:cut((s.items.length>1?`[${s.index+1}/${s.items.length}] `:'')+it.question,300),options:it.options.map(text=>({text})),is_anonymous:Boolean(s.anonymous),type:quiz?'quiz':'regular'};
  if(quiz){p.correct_option_id=it.correct_idx;if(it.explanation)p.explanation=cut(it.explanation,200);}else p.allows_multiple_answers=Boolean(s.multiple);
  if(s.timer>=5&&s.timer<=600)p.open_period=s.timer;
  try{const msg=await api.sendPoll(p);s.sent++;if(quiz&&!s.anonymous&&msg.poll&&!s.retry)s.polls[msg.poll.id]=it.correct_idx;if(s.items.length===1&&s.pin&&!s.retry)await api.pinChatMessage({chat_id:s.chatId,message_id:msg.message_id,disable_notification:true}).catch(()=>{});}
  catch(error){const delay=Number(error?.parameters?.retry_after||0);if(delay&&!s.retry){s.retry=true;await save(s);await tasks.enqueue('menu_studio_tick',{id},{delay:Math.min(Math.trunc(delay)+1,20)});return;}if(s.items.length===1&&!s.retry)await api.sendMessage({chat_id:s.uid,text:`⚠️ Poll send failed: <code>${escape(cut(error?.message||error,180))}</code>`,parse_mode:'HTML'});}
  s.retry=false;s.index++;
  if(s.items.length>1&&(s.index===s.items.length||s.index%2===0||s.index===1))await api.editMessageText({chat_id:s.uid,message_id:s.statusId,text:`🚀 <b>Running: ${escape(s.title)}</b>\n📍 <b>Target:</b> ${escape(s.chatTitle)}\n📊 <b>Sent:</b> <code>${s.sent}/${s.items.length}</code>  |  ⏱️ <b>Gap:</b> ${s.timer}s`,parse_mode:'HTML',reply_markup:s.index<s.items.length?stopMarkup(id):null}).catch(()=>{});
  // Preserve a stop request written while the Bot API operation was in flight.
  s.stopped=Boolean((await readStudioSession(id))?.stopped);await save(s);
  if(s.index<s.items.length&&!s.stopped){s.waitUntil=Date.now()+(quiz?Math.max(5,s.timer):2)*1000;await save(s);await tasks.enqueue('menu_studio_tick',{id},{delay:1});return;}
 }
 if(s.phase==='send'){
  await logProLaunch(s.kind,s.title,s.chatId,s.chatTitle,s.items.length,s.sent,s.uid);s.phase='finish';await save(s);
  if(s.items.length>1&&s.quiz&&!s.anonymous&&s.sent>0&&!s.stopped){await tasks.enqueue('menu_studio_tick',{id},{delay:Math.min(Math.max(5,s.timer),35)});return;}
 }
 if(s.items.length>1&&s.quiz&&!s.anonymous&&s.sent>0){
  const scores=await db.all('SELECT * FROM menu_studio_scores WHERE session_id=:id ORDER BY correct DESC,answered DESC LIMIT 15',{':id':id});
  const lines=['🏆 <b>ELISHA QUIZ LEADERBOARD</b>','━━━━━━━━━━━━━━━━━━',`📖 <b>${escape(s.title)}</b> (${s.sent} Qs)`,''];
  if(scores.length)scores.forEach((sc,i)=>lines.push(`${['🥇','🥈','🥉'][i]||`${i+1}.`} <b>${escape(sc.name)}</b> — <code>${sc.correct}/${s.sent}</code> (${roundEven(sc.answered?sc.correct/sc.answered*100:0)}%)`));else lines.push('<i>No votes recorded for this round.</i>');lines.push('\n— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨');
  await api.sendMessage({chat_id:s.chatId,text:lines.join('\n'),parse_mode:'HTML'}).catch(()=>{});
 }
 s.phase='done';await save(s);
 await api.editMessageText({chat_id:s.uid,message_id:s.statusId,text:`✅ <b>Finished: ${escape(s.title)}${s.stopped?' (Stopped by Owner)':''}</b>\n📍 <b>Target:</b> ${escape(s.chatTitle)}\n📊 <b>Delivered:</b> <code>${s.sent}/${s.items.length}</code> polls`,parse_mode:'HTML'}).catch(()=>{});
}
export async function recordStudioPollAnswer(pa){
 if(!pa?.user)return false;
 const rows=await db.all("SELECT data FROM menu_studio_sessions WHERE json_extract(data,'$.phase')!='done'");
 for(const row of rows){const s=JSON.parse(row.data);if(!Object.hasOwn(s.polls,pa.poll_id))continue;
  await db.run('INSERT INTO menu_studio_scores(session_id,user_id,name,correct,answered) VALUES (:sid,:uid,:name,:ok,1) ON CONFLICT(session_id,user_id) DO UPDATE SET correct=correct+excluded.correct,answered=answered+1',{':sid':s.id,':uid':pa.user.id,':name':pa.user.first_name||pa.user.username||'Scholar',':ok':Number((pa.option_ids||[]).includes(s.polls[pa.poll_id]))});return true;
 }return false;
}

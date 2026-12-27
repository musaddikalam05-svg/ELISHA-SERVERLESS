import {db,kv} from 'sdk';
import {api} from './tg_api.js';
import {isOwner,getOwnerIds} from './config.js';
import {getModeBool,getModeFlag,setModeFlag,toggleModeFlag} from './native_modes_settings.js';
const escape=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#x27;');
const cut=(s,n)=>Array.from(String(s)).slice(0,n).join('');
const key=uid=>`elisha:native_owner_input:${uid}`;
const button=(text,callback_data)=>({text,callback_data});
const stamp=()=>new Date(Date.now()+19800000).toISOString().slice(0,19).replace('T',' ')+' IST';
export async function addNativeTrustedBot(identifier,label='') {
 const clean=String(identifier||'').trim().replace(/^@+/,'').toLowerCase();if(!clean)throw new Error('Bot username or numeric ID required.');
 await db.run('INSERT OR REPLACE INTO bot2bot_whitelist(bot_identifier,label,added_at) VALUES (:id,:label,:at)',{':id':clean,':label':label||clean,':at':stamp()});return clean;
}
export async function renderNativeSecretary(){
 const [connections,logs,away,alert,text]=await Promise.all([db.all('SELECT * FROM secretary_connections ORDER BY updated_at DESC'),db.all('SELECT * FROM secretary_deleted_logs ORDER BY id DESC LIMIT 5'),getModeBool('secretary_away_mode'),getModeBool('secretary_del_alert'),getModeFlag('secretary_away_text')]);
 const lines=['💼 <b>ELISHA SECRETARY MODE PRO (/secretary)</b>','━━━━━━━━━━━━━━━━━━━━━━━━',`• <b>Connected Business Accounts:</b> <code>${connections.length}</code>`,`• <b>Away Auto-Reply:</b> ${away?'🟢 ON':'⚪ OFF'}`,`• <b>Deleted DM Forensic Alerts:</b> ${alert?'🟢 ON':'🔴 OFF'}`,`• <b>Away Message:</b> <i>${escape(cut(text,90))}</i>`,''];
 for(const c of connections.slice(0,5))lines.push(`• 👤 <b>${escape(c.user_name||c.user_id)}</b> · ${c.is_enabled?'🟢 Active':'⏸️ Paused'}`);
 if(logs.length){lines.push('\n🗑️ <b>Recent Deleted Business DMs:</b>');for(const d of logs.slice(0,3))lines.push(`• <b>${escape(d.sender_name||'User')}:</b> <i>${escape(cut(d.deleted_text,70))}</i>`);}
 return {text:lines.join('\n'),reply_markup:{inline_keyboard:[[button(`🌙 Away Reply: ${away?'ON':'OFF'}`,'nmsec:away'),button(`🗑️ Del Alerts: ${alert?'ON':'OFF'}`,'nmsec:delalert')],[button('✏️ Edit Away Text','nmsec:editaway'),button('⬅️ All Modes Hub','nmmodes:home')]]}};
}
export async function renderNativeBot2Bot(){
 const [on,max,rows,blocked]=await Promise.all([getModeBool('bot2bot_shield'),getModeFlag('bot2bot_max_turns'),db.all('SELECT * FROM bot2bot_whitelist ORDER BY added_at DESC'),db.get("SELECT value FROM native_control_counters WHERE key='b2b_blocked'")]);
 const lines=['🤖🤝🤖 <b>BOT-TO-BOT ANTI-LOOP FIREWALL (/bot2bot)</b>','━━━━━━━━━━━━━━━━━━━━━━━━',`• <b>Shield Status:</b> ${on?'🟢 ACTIVE (Loop-Protected)':'🔴 OFF'}`,`• <b>Max Consecutive Bot Turns:</b> <code>${escape(max||'2')}</code> (then 60s circuit-breaker)`,`• <b>Infinite Loops Blocked:</b> <code>${Number(blocked?.value||0)}</code>`,`• <b>Trusted Whitelisted Bots:</b> <code>${rows.length}</code>`,''];
 if(rows.length)for(const row of rows.slice(0,8))lines.push(`• ✅ <code>${escape(row.bot_identifier)}</code>`);else lines.push('<i>Whitelist khali hai — add a trusted bot username/ID below so Elisha can safely talk to it without infinite loops!</i>');
 return {text:lines.join('\n'),reply_markup:{inline_keyboard:[[button(`Shield: ${on?'ON':'OFF'}`,'nmb2b:tog'),button(`Max Turns: ${max||'2'}`,'nmb2b:turns')],[button('➕ Add Trusted Bot','nmb2b:add'),button('⬅️ All Modes Hub','nmmodes:home')]]}};
}
export async function handleNativeControlCommand(msg){
 const parts=String(msg.text||'').trim().split(/\s+/),cmd=parts[0].split('@')[0].toLowerCase();if(!['/secretary','/bot2bot','/mybots','/modes'].includes(cmd))return false;
 if(parts[0].includes('@')&&parts[0].split('@')[1].toLowerCase()!==String((await api.getMe()).username||'').toLowerCase())return false;
 if(!msg.from||!await isOwner(msg.from.id))return true;
 if(cmd==='/bot2bot'&&parts.length>2){
  const action=parts[1].toLowerCase();
  if(action==='add'){const added=await addNativeTrustedBot(parts[2]);await api.sendMessage({chat_id:msg.chat.id,text:`✅ Added <code>${escape(added)}</code> to Bot-to-Bot whitelist.`,parse_mode:'HTML'});return true;}
  if(['del','rm','remove'].includes(action)){await db.run('DELETE FROM bot2bot_whitelist WHERE bot_identifier=:id',{':id':parts[2].trim().replace(/^@+/,'').toLowerCase()});await api.sendMessage({chat_id:msg.chat.id,text:'🗑️ Removed from Bot-to-Bot whitelist.',parse_mode:'HTML'});return true;}
 }
 const view=cmd==='/modes'?await renderNativeModesHub():cmd==='/mybots'?await renderManagedBots():cmd==='/secretary'?await renderNativeSecretary():await renderNativeBot2Bot();await api.sendMessage({chat_id:msg.chat.id,...view,parse_mode:'HTML'});return true;
}
export async function handleNativeControlCallback(cq){
 const [prefix,action,target]=String(cq.data||'').split(':');
 if(prefix==='nmmodes'&&['home','tog'].includes(action)){
  if(!await isOwner(cq.from?.id)){await api.answerCallbackQuery({callback_query_id:cq.id,text:'Owner only.',show_alert:true});return true;}
  const text=action==='tog'?`${target}: ${await toggleModeFlag(target)?'ON':'OFF'}`:'';
  await api.answerCallbackQuery({callback_query_id:cq.id,...(text?{text}:{})});
  await api.editMessageText({...await renderNativeModesHub(),parse_mode:'HTML',...(cq.inline_message_id?{inline_message_id:cq.inline_message_id}:{chat_id:cq.message.chat.id,message_id:cq.message.message_id})});return true;
 }
 if(prefix==='nmbm'||(prefix==='nmmodes'&&action==='open'&&target==='mybots'))return handleManagedBotCallback(cq);
 const secretary=prefix==='nmsec'||(prefix==='nmmodes'&&action==='open'&&target==='sec');
 const bots=prefix==='nmb2b'||(prefix==='nmmodes'&&action==='open'&&target==='b2b');if(!secretary&&!bots)return false;
 if(!await isOwner(cq.from?.id)){await api.answerCallbackQuery({callback_query_id:cq.id,text:'Owner only.',show_alert:true});return true;}
 let toast='';
 if(secretary&&action==='away')toast=`Away Mode: ${await toggleModeFlag('secretary_away_mode')?'ON':'OFF'}`;
 if(secretary&&action==='delalert')toast=`Deleted DM Alerts: ${await toggleModeFlag('secretary_del_alert')?'ON':'OFF'}`;
 if(bots&&action==='tog')toast=`Bot2Bot Shield: ${await toggleModeFlag('bot2bot_shield')?'ON':'OFF'}`;
 if(bots&&action==='turns'){const old=Number(await getModeFlag('bot2bot_max_turns')||2),next=old>=3?1:old+1;await setModeFlag('bot2bot_max_turns',String(next));toast=`Max Turns: ${next}`;}
 if(action==='editaway'||action==='add'){
  await kv.set(key(cq.from.id),{mode:action==='editaway'?'away_text':'b2b_add'});
  await api.answerCallbackQuery({callback_query_id:cq.id,text:action==='editaway'?'✏️ Type new Away reply text in DM':'✏️ Send bot @username or ID'});
  await api.sendMessage({chat_id:cq.from.id,text:action==='editaway'?'✏️ <b>Send new Secretary Away Auto-Reply text:</b>\n<i>(Type /cancel to abort)</i>':'🤖 <b>Send trusted Bot @username or numeric Bot ID to whitelist:</b>\n<i>(Type /cancel to abort)</i>',parse_mode:'HTML'});return true;
 }
 await api.answerCallbackQuery({callback_query_id:cq.id,...(toast?{text:toast}:{})});
 const view=secretary?await renderNativeSecretary():await renderNativeBot2Bot();
 await api.editMessageText({...view,parse_mode:'HTML',...(cq.inline_message_id?{inline_message_id:cq.inline_message_id}:{chat_id:cq.message.chat.id,message_id:cq.message.message_id})});return true;
}
export async function clearNativeOwnerInput(uid){await kv.delete(key(uid));}
export async function consumeNativeOwnerInput(msg){
 if(!msg.from||!msg.text||msg.chat?.type!=='private'||msg.text.trim().startsWith('/')||!await isOwner(msg.from.id))return false;const state=await kv.get(key(msg.from.id));if(!state)return false;
 const text=msg.text.trim();await kv.delete(key(msg.from.id));
 if(['/cancel','cancel'].includes(text.toLowerCase())){await api.sendMessage({chat_id:msg.chat.id,text:'✖️ Cancelled.'});return true;}
 if(state.mode==='away_text'){await setModeFlag('secretary_away_text',cut(text,600));await api.sendMessage({chat_id:msg.chat.id,text:'✅ Updated Secretary Away Auto-Reply message!',parse_mode:'HTML'});}
 else if(state.mode==='b2b_add'){const added=await addNativeTrustedBot(text);await api.sendMessage({chat_id:msg.chat.id,text:`✅ Added <code>${escape(added)}</code> to Bot-to-Bot whitelist!`,parse_mode:'HTML'});}
 return true;
}
export async function recordNativeBusinessConnection(bc){
 if(!bc?.id)return;
 await db.run('INSERT INTO secretary_connections(bc_id,user_id,user_name,can_reply,is_enabled,updated_at) VALUES (:id,:uid,:name,:reply,:enabled,:at) ON CONFLICT(bc_id) DO UPDATE SET user_id=excluded.user_id,user_name=excluded.user_name,can_reply=excluded.can_reply,is_enabled=excluded.is_enabled,updated_at=excluded.updated_at',{':id':bc.id,':uid':bc.user?.id||0,':name':String(bc.user?.first_name||bc.user?.username||bc.user?.id||0),':reply':Number(Boolean(bc.can_reply||bc.rights?.can_reply)),':enabled':Number(bc.is_enabled!==false),':at':stamp()});
}
export async function nativeBusinessAway(msg){
 if(!await getModeBool('secretary_mode')||!await getModeBool('secretary_away_mode'))return;
 if(!msg.business_connection_id||!msg.from||msg.from.is_bot||msg.from.id!==msg.chat?.id)return;
 const text=await getModeFlag('secretary_away_text');if(text)await api.sendMessage({chat_id:msg.chat.id,text,business_connection_id:msg.business_connection_id}).catch(()=>{});
}

export async function cacheNativeBusinessMessage(msg){
 if(!msg.chat?.id||!msg.message_id)return;
 await db.run('INSERT INTO secretary_business_cache(chat_id,message_id,text) VALUES (:cid,:mid,:text) ON CONFLICT(chat_id,message_id) DO UPDATE SET text=excluded.text',{':cid':msg.chat.id,':mid':msg.message_id,':text':String(msg.text||msg.caption||'')});
}
export async function nativeDeletedBusinessMessages(update){
 if(!await getModeBool('secretary_del_alert'))return;
 const cid=Number(update.chat?.id||0),sender=String(update.chat?.first_name||update.chat?.title||cid),mids=(update.message_ids||[]).filter(x=>/^\d+$/.test(String(x))).map(Number),recovered=[];
 for(const mid of mids.slice(0,5)){const row=await db.get('SELECT text FROM secretary_business_cache WHERE chat_id=:cid AND message_id=:mid',{':cid':cid,':mid':mid});if(row?.text)recovered.push(row.text);}
 const summary=recovered.length?recovered.join(' | '):`(Message IDs: [${mids.join(', ')}])`;
 await db.run('INSERT INTO secretary_deleted_logs(bc_id,chat_id,message_id,sender_name,deleted_text,created_at) VALUES (:bc,:cid,:mid,:name,:text,:at)',{':bc':String(update.business_connection_id||''),':cid':cid,':mid':mids[0]||0,':name':sender,':text':cut(summary,1500),':at':stamp()});
 const owner=(await getOwnerIds())[0];if(owner)await api.sendMessage({chat_id:owner,text:`🗑️ <b>Secretary Alert · Deleted Business DM</b>\n• <b>From:</b> ${escape(sender)} (<code>${cid}</code>)\n• <b>Deleted Text:</b> <blockquote>${escape(cut(summary,600))}</blockquote>`,parse_mode:'HTML'}).catch(()=>{});
}

export async function saveManagedBot(id,username,name,owner,token='') {
 await db.run("INSERT INTO managed_bots(bot_id,bot_username,bot_name,owner_user_id,bot_token,status,created_at,updated_at) VALUES (:id,:username,:name,:owner,:token,'active',:at,:at) ON CONFLICT(bot_id) DO UPDATE SET bot_username=COALESCE(NULLIF(excluded.bot_username,''),managed_bots.bot_username),bot_name=COALESCE(NULLIF(excluded.bot_name,''),managed_bots.bot_name),owner_user_id=excluded.owner_user_id,bot_token=COALESCE(NULLIF(excluded.bot_token,''),managed_bots.bot_token),status='active',updated_at=excluded.updated_at",{':id':id,':username':String(username||'').replace(/^@+/,''),':name':name||'',':owner':owner,':token':token,':at':stamp()});
}
export async function renderManagedBots(){
 const [me,bots]=await Promise.all([api.getMe(),db.all('SELECT * FROM managed_bots ORDER BY updated_at DESC')]);
 const username=String(me.username||'Elisha_m_bot'),slug=`elisha_helper_${Math.floor(Math.random()*900)+100}_bot`;
 const lines=['🤖 <b>ELISHA BOT MANAGEMENT MODE (/mybots)</b>','━━━━━━━━━━━━━━━━━━━━━━━━',`• <b>Parent Manager Bot:</b> @${escape(username)}`,`• <b>Managed Sub-Bots:</b> <code>${bots.length}</code>`,''];
 const rows=[[{text:'➕ Create New Managed Sub-Bot',url:`https://t.me/newbot/${username}/${slug}?name=Elisha%20Helper`}]];
 if(bots.length)for(const b of bots.slice(0,8)){const un=b.bot_username||String(b.bot_id);lines.push(`• <b>${escape(b.bot_name||un)}</b> (@${escape(un)} · <code>${b.bot_id}</code>)`);rows.push([button(`🔑 Token @${cut(un,14)}`,`nmbm:tok:${b.bot_id}`),button('🔄 Rotate',`nmbm:rot:${b.bot_id}`),button('🗑️',`nmbm:del:${b.bot_id}`)]);}
 else lines.push("<i>Tap 'Create New Managed Sub-Bot' above — jaise hi aap Telegram me confirm karoge, ELISHA automatically token capture karke yahan save kar legi!</i>");
 rows.push([button('⬅️ All Modes Hub','nmmodes:home')]);return {text:lines.join('\n'),reply_markup:{inline_keyboard:rows}};
}
async function handleManagedBotCallback(cq){
 if(!await isOwner(cq.from?.id)){await api.answerCallbackQuery({callback_query_id:cq.id,text:'Owner only.',show_alert:true});return true;}
 const parts=cq.data.split(':'),action=parts[1],id=/^\d+$/.test(parts[2]||'')?Number(parts[2]):0;
 if(['tok','rot'].includes(action)&&id){
  let bot=await db.get('SELECT * FROM managed_bots WHERE bot_id=:id',{':id':id}),token=action==='tok'?bot?.bot_token||'':'';
  if(!token){try{token=String(await api[action==='tok'?'getManagedBotToken':'replaceManagedBotToken']({user_id:id})||'');if(token)await saveManagedBot(id,action==='tok'?bot?.bot_username:'',action==='tok'?bot?.bot_name:'',cq.from.id,token);}catch(e){if(action==='rot'){await api.answerCallbackQuery({callback_query_id:cq.id,text:'Failed: '+cut(e.description||e.message||'error',100),show_alert:true});return true;}}}
  if(action==='rot'&&!token){await api.answerCallbackQuery({callback_query_id:cq.id,text:'Failed: error',show_alert:true});return true;}
  await api.answerCallbackQuery({callback_query_id:cq.id,text:action==='tok'?'🔑 Token fetched!':'🔄 Token rotated!'});
  await api.sendMessage({chat_id:cq.from.id,text:token?(action==='tok'?`🔑 <b>Managed Bot Token (<code>${id}</code>):</b>\n<code>${escape(token)}</code>`:`🔄 <b>New Rotated Token (<code>${id}</code>):</b>\n<code>${escape(token)}</code>`):'⚠️ Token not available yet from Telegram Bot API.',parse_mode:'HTML'});return true;
 }
 if(action==='del'&&id){await db.run('DELETE FROM managed_bots WHERE bot_id=:id',{':id':id});await api.answerCallbackQuery({callback_query_id:cq.id,text:'🗑️ Removed from list'});await api.editMessageText({...await renderManagedBots(),parse_mode:'HTML',...(cq.inline_message_id?{inline_message_id:cq.inline_message_id}:{chat_id:cq.message.chat.id,message_id:cq.message.message_id})});return true;}
 await api.answerCallbackQuery({callback_query_id:cq.id});
 if(action==='open')await api.editMessageText({...await renderManagedBots(),parse_mode:'HTML',...(cq.inline_message_id?{inline_message_id:cq.inline_message_id}:{chat_id:cq.message.chat.id,message_id:cq.message.message_id})});
 return true;
}
export async function captureManagedBot(update){
 const b=update.bot||{},user=update.user||{};if(!b.id)return;let token='';
 try{token=String(await api.getManagedBotToken({user_id:b.id})||'');}catch{}
 const un=String(b.username||'').replace(/^@+/,''),name=b.first_name||un;await saveManagedBot(b.id,un,name,user.id||0,token);
 if(user.id&&await isOwner(user.id))await api.sendMessage({chat_id:user.id,text:`🤖 <b>New Managed Sub-Bot Linked!</b>\n• <b>Bot:</b> ${escape(name)} (@${escape(un)})\n• <b>ID:</b> <code>${b.id}</code>\n• <b>Token:</b> ${token?'✅ Auto-Captured':'⏳ Pending'}\nOpen <code>/mybots</code> to manage or rotate token.`,parse_mode:'HTML'}).catch(()=>{});
}

export async function renderNativeModesHub(){
 const names=['threaded_streaming','inline_mode','guest_chat_mode','guard_mode_default','secretary_mode','bot2bot_shield'];
 const flags=Object.fromEntries(await Promise.all(names.map(async k=>[k,await getModeBool(k)]))),on=k=>flags[k]?'🟢 ON':'🔴 OFF';
 const bots=await db.all('SELECT bot_id FROM managed_bots'),extra=await kv.get('elisha:nminl_cfg_v8')||{};
 const text='⚡ <b>ELISHA NATIVE MODES &amp; THREADS HUB (/modes)</b>\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n'+
 `1️⃣ <b>Threaded + Live Stream:</b> ${on('threaded_streaming')} (<code>/threads</code>)\n`+
 `2️⃣ <b>Inline Mode (@Elisha_m_bot):</b> ${on('inline_mode')}\n`+
 '3️⃣ <b>Inline-Style Callbacks:</b> 🟢 ACTIVE (<code>inline_message_id</code>)\n'+
 `4️⃣ <b>Bot Management Mode:</b> 🟢 ACTIVE (${bots.length} sub-bots · <code>/mybots</code>)\n`+
 `5️⃣ <b>Guest Chat Mode:</b> ${on('guest_chat_mode')}\n`+
 `6️⃣ <b>Guard Mode (Mini App Gate):</b> ${on('guard_mode_default')} (<code>/guardmode</code>)\n`+
 `7️⃣ <b>Secretary Mode Pro:</b> ${on('secretary_mode')} (<code>/secretary</code>)\n`+
 `8️⃣ <b>Bot-to-Bot Loop Shield:</b> ${on('bot2bot_shield')} (<code>/bot2bot</code>)\n`+
 `9️⃣ <b>Inline &amp; Reply Whispers:</b> ${extra.inline_whisper_pro!==false?'🟢 ON':'🔴 OFF'} (Burn · Anon · Secret)\n`+
 `🔟 <b>Chat &amp; Name History:</b> ${(extra.inline_chat_history!==false||extra.inline_name_history!==false)?'🟢 ON':'🔴 OFF'} (Inline &amp; Reply)\n`;
 const tog=(label,key)=>button(`${label}: ${flags[key]?'ON':'OFF'}`,`nmmodes:tog:${key}`);
 return {text,reply_markup:{inline_keyboard:[[tog('🧵 Stream','threaded_streaming'),tog('🔍 Inline','inline_mode')],[tog('💬 Guest Chat','guest_chat_mode'),tog('🛡️ Guard Mode','guard_mode_default')],[tog('💼 Secretary','secretary_mode'),tog('🤖 Bot2Bot','bot2bot_shield')],[button('🤖 /mybots','nmmodes:open:mybots'),button('🛡️ /guardmode','nmmodes:open:guard'),button('💼 /secretary','nmmodes:open:sec')],[button('🤫 Inline · Whisper · History Studio','nmmodes:open:inlhub')]]}};
}

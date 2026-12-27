// Telegram entity offsets use UTF-16, as do JavaScript string indices.
const esc=value=>String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#x27;');
const cut=(value,n)=>Array.from(String(value)).slice(0,n).join('');
export function extractSettingsHtml(msg) {
 const raw=String(msg.text||msg.caption||''),entities=msg.entities||msg.caption_entities||[];
 if(!entities.length)return raw.trim();
 const tags={bold:['b','b'],italic:['i','i'],underline:['u','u'],strikethrough:['s','s'],spoiler:['span class="tg-spoiler"','span'],code:['code','code'],blockquote:['blockquote','blockquote'],expandable_blockquote:['blockquote expandable','blockquote']};
 const spans=entities.map(e=>{
  let pair=tags[e.type];
  if(e.type==='pre')pair=e.language?[`pre><code class="language-${esc(e.language)}"`,'code></pre']:['pre','pre'];
  if(e.type==='text_link')pair=[`a href="${esc(e.url)}"`,'a'];
  if(e.type==='text_mention')pair=[`a href="tg://user?id=${e.user.id}"`,'a'];
  if(e.type==='custom_emoji')pair=[`tg-emoji emoji-id="${esc(e.custom_emoji_id)}"`,'tg-emoji'];
  return pair?{start:e.offset,end:e.offset+e.length,open:'<'+pair[0]+'>',close:'</'+pair[1]+'>',length:e.length}:null;
 }).filter(Boolean);
 let html='';
 for(let i=0;i<=raw.length;i++){
  for(const e of spans.filter(e=>e.end===i).sort((a,b)=>b.start-a.start))html+=e.close;
  for(const e of spans.filter(e=>e.start===i).sort((a,b)=>b.length-a.length))html+=e.open;
  if(i<raw.length)html+=esc(raw[i]);
 }
 return html.trim().replace(/&lt;(\/?(?:b|strong|i|em|u|ins|s|strike|del|code|pre|blockquote|tg-spoiler|a(?:\s+href=[^&]+)?|tg-emoji(?:\s+emoji-id=[^&]+)?))&gt;/gi,(_,tag)=>'<'+tag.replaceAll('&quot;','"')+'>');
}
export function parseSettingsButtons(raw) {
 const rows=[];
 for(const line of String(raw||'').split(/\r?\n/)){
  const row=[];
  for(const part of line.trim().split(/\s*(?:&&|\|\|)\s*/)){
   const chunk=part.trim();if(!chunk)continue;
   const match=chunk.match(/^(.*?)\s*(?:[-–—]|\|)\s*(.*)$/),url=chunk.match(/\s+((?:https?:\/\/|tg:\/\/|t\.me\/|telegram\.me\/|www\.|@)\S+)$/i);
   let title='',target='';
   if(match&&match[1].trim()&&match[2].trim()){title=match[1].trim();target=match[2].trim();}
   else if(url){title=chunk.slice(0,url.index).trim();target=url[1].trim();}
   title=cut(title,60);if(!title||!target)continue;
   if(/^(popup|alert):/i.test(target))row.push({type:target.slice(0,5).toLowerCase(),text:title,value:cut(target.slice(6).trim(),190)});
   else {let value=target;if(value.startsWith('@')&&value.length>1)value='https://t.me/'+value.slice(1);else if(!/^(https?:\/\/|tg:\/\/)/i.test(value))value='https://'+value;row.push({type:'url',text:title,value});}
  }
  if(row.length)rows.push(row);
 }
 return rows;
}
export function settingsButtonMarkup(gid,buttons) {
 const rows=(buttons||[]).map((row,r)=>row.map((b,c)=>{
  if(b.url||b.callback_data)return b; // Previously persisted JS-format buttons.
  const type=b.type||'url',value=String(b.value||'').trim(),emoji=String(b.emoji||'').trim(),icon=String(b.icon_custom_emoji_id||'').trim();
  let label=String(b.text||'Button');if(!icon&&emoji&&!label.startsWith(emoji))label=emoji+' '+label;
  const out={text:cut(label,64)};
  if(['url','web_app'].includes(type)&&value)out.url=value;
  else if(['popup','alert'].includes(type))out.callback_data=`wbtn:${gid}:${r}:${c}`;
  else if(type==='copy'&&value)out.copy_text={text:cut(value,256)};
  else return null;
  if(['primary','success','danger'].includes(b.style))out.style=b.style;
  if(/^\d+$/.test(icon))out.icon_custom_emoji_id=icon;
  return out;
 }).filter(Boolean)).filter(row=>row.length);
 return rows.length?{inline_keyboard:rows}:undefined;
}
export function renderSettingsPlaceholders(template,user,groupName,rules='') {
 const date=new Date(Date.now()+19800000),first=esc(user.first_name||'Member'),last=esc(user.last_name||''),hour=date.getUTCHours();
 const pad=x=>String(x).padStart(2,'0');
 const vars={id:String(user.id||''),name:first,first_name:first,surname:last,last_name:last,namesurname:(first+' '+last).trim(),fullname:(first+' '+last).trim(),lang:esc(user.language_code||'en'),date:`${pad(date.getUTCDate())}/${pad(date.getUTCMonth()+1)}/${date.getUTCFullYear()}`,time:`${pad(hour%12||12)}:${pad(date.getUTCMinutes())} ${hour>=12?'PM':'AM'}`,weekday:['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'][date.getUTCDay()],mention:`<a href="tg://user?id=${user.id||''}">${first}</a>`,username:user.username?'@'+esc(user.username):first,groupname:esc(groupName||'Group'),chatname:esc(groupName||'Group'),rules:esc(rules||'No rules set.')};
 return String(template||'').replace(/\{([a-zA-Z_]+)\}/g,(match,key)=>vars[key.toLowerCase()]??match);
}
export async function sendSettingsMedia(api,params,type,fileId,text) {
 const methods={photo:'sendPhoto',video:'sendVideo',animation:'sendAnimation',document:'sendDocument',sticker:'sendSticker'};
 const method=methods[type];if(!method)throw new Error('Unsupported customizer media type');
 const sent=await api[method]({...params,[type]:fileId,...(type!=='sticker'&&text?{caption:text,parse_mode:'HTML'}:{})});
 if(type==='sticker'&&text)await api.sendMessage({...params,text,parse_mode:'HTML'});
 return sent;
}

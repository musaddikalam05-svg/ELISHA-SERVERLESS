import {db} from 'sdk';
export const DEFAULT_MODE_FLAGS={"threaded_streaming": "1", "auto_sidebar_threads": "1", "inline_mode": "1", "guest_chat_mode": "1", "guard_mode_default": "1", "secretary_mode": "1", "secretary_away_mode": "0", "secretary_away_text": "Abhi thoda busy hoon — message mil gaya hai, jaldi reply karunga ✨", "secretary_del_alert": "1", "bot2bot_shield": "1", "bot2bot_max_turns": "2", "bot2bot_cooldown_sec": "60"};
export async function getModeFlag(key) {
 const row=await db.get('SELECT value FROM native_mode_settings WHERE key=:key',{':key':key});
 return row?.value!==null&&row?.value!==undefined?String(row.value):DEFAULT_MODE_FLAGS[key]??'0';
}
export const getModeBool=async key=>['1','true','yes','on'].includes((await getModeFlag(key)).trim().toLowerCase());
export async function setModeFlag(key,value) {
 const date=new Date(Date.now()+19800000),pad=n=>String(n).padStart(2,'0');
 const stamp=`${date.getUTCFullYear()}-${pad(date.getUTCMonth()+1)}-${pad(date.getUTCDate())} ${pad(date.getUTCHours())}:${pad(date.getUTCMinutes())}:${pad(date.getUTCSeconds())} IST`;
 await db.run('INSERT INTO native_mode_settings(key,value,updated_at) VALUES (:key,:value,:at) ON CONFLICT(key) DO UPDATE SET value=excluded.value,updated_at=excluded.updated_at',{':key':key,':value':String(value),':at':stamp});
}
export async function toggleModeFlag(key){const next=!await getModeBool(key);await setModeFlag(key,next?'1':'0');return next;}

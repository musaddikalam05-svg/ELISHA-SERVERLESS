import { api } from './tg_api.js';
import { getSettingsActorRole, enforceToggleLock, enforceParentLock, NO_ACCESS_ALERT } from './settings_rbac.js';
const TITLES = {"blacklist": "Blacklist", "join_block": "Join block", "leave_block": "Leave block", "join_leave_block": "Join-Leave block", "multi_join_block": "Multiple joins block", "block_bots": "Block adding bots"};

// Gate only: allowed callbacks continue to their downstream Phase 3 handler.
export async function allowAdvancedBlockCallback(cq) {
  const parts=String(cq.data || '').split(':');
  if(parts[0]!=='adv' || !['bview','btog','bpen','bex','brm','brogue'].includes(parts[2]) || parts.length<4) return true;
  const gid=Number(parts[1]);
  if(!Number.isSafeInteger(gid)) return true;
  if(!await getSettingsActorRole(gid,cq.from?.id)) {
    await api.answerCallbackQuery({callback_query_id:cq.id,text:NO_ACCESS_ALERT,show_alert:true}).catch(()=>{});
    return false;
  }
  const code=parts[3], title=TITLES[code] || code.replaceAll('_',' ').replace(/\b\w/g,c=>c.toUpperCase());
  if(parts[2]==='bview') return true;
  if(parts[2]==='btog') return parts.length<5 || await enforceToggleLock(cq,gid,`block:${code}`,title,parts[4]==='1');
  if(parts[2]==='bpen' && parts.length<5) return true;
  return enforceParentLock(cq,gid,`block:${code}`,title);
}

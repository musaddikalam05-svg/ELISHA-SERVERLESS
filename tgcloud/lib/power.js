import { kv, api } from 'sdk';
import { CONFIG, isOwner } from './config.js';

// Sole user-authorized deviation from the Python reference.
const KEY = 'elisha:master_power';
export async function isPowerEnabled() {
  return (await kv.get(KEY)) !== false;
}
export async function handlePowerCommand(msg) {
  const match = /^\/power(?:@(\w+))?(?:\s+([\s\S]*))?$/i.exec((msg?.text || '').trim());
  if (!match) return false;
  if (match[1] && match[1].toLowerCase() !== CONFIG.botUsername.toLowerCase()) return true;
  if (msg.chat?.type !== 'private' || msg.sender_chat || !await isOwner(msg.from?.id)) return true;
  const value = (match[2] || '').trim().toUpperCase();
  if (value && !['ON','OFF'].includes(value)) {
    await api.sendMessage({chat_id:msg.chat.id,text:'Use /power ON or /power OFF.'});
    return true;
  }
  if (value) await kv.set(KEY,value === 'ON');
  await api.sendMessage({chat_id:msg.chat.id,text:'Power is '+(await isPowerEnabled()?'ON.':'OFF.')});
  return true;
}

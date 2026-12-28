import { protectUpdate } from '../lib/runtime_ready.js';
import {nativeBusinessAway,cacheNativeBusinessMessage} from '../lib/native_controls.js';
import {isPowerEnabled} from '../lib/power.js';
async function handleUpdate(update){if(update.business_connection_id && update.chat?.id && update.message_id && await isPowerEnabled()){await cacheNativeBusinessMessage(update);await nativeBusinessAway(update);}}

export default protectUpdate('business_message', handleUpdate);

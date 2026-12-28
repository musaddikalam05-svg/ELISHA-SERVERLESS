import { protectUpdate } from '../lib/runtime_ready.js';
import {nativeDeletedBusinessMessages} from '../lib/native_controls.js';
import {isPowerEnabled} from '../lib/power.js';
async function handleUpdate(update){if(update.business_connection_id && update.chat?.id && Array.isArray(update.message_ids) && update.message_ids.length && await isPowerEnabled())await nativeDeletedBusinessMessages(update);}

export default protectUpdate('deleted_business_messages', handleUpdate);

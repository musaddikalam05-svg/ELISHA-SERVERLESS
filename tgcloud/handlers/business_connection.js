import { protectUpdate } from '../lib/runtime_ready.js';
import {recordNativeBusinessConnection} from '../lib/native_controls.js';
import {isPowerEnabled} from '../lib/power.js';
async function handleUpdate(update){if(update.id && update.user?.id && await isPowerEnabled())await recordNativeBusinessConnection(update);}

export default protectUpdate('business_connection', handleUpdate);

import { protectUpdate } from '../lib/runtime_ready.js';
import {isPowerEnabled} from '../lib/power.js';
import {captureManagedBot} from '../lib/native_controls.js';
async function handleUpdate(update){if(await isPowerEnabled())await captureManagedBot(update);}

export default protectUpdate('managed_bot', handleUpdate);

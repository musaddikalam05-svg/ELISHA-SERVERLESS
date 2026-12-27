import {nativeDeletedBusinessMessages} from '../lib/native_controls.js';
import {isPowerEnabled} from '../lib/power.js';
export default async function(update){if(await isPowerEnabled())await nativeDeletedBusinessMessages(update);}

import {isPowerEnabled} from '../lib/power.js';
import {captureManagedBot} from '../lib/native_controls.js';
export default async function(update){if(await isPowerEnabled())await captureManagedBot(update);}

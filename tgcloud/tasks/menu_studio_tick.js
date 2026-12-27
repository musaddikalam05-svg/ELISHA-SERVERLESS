import {tickStudioBatch} from '../lib/menu_studio_batch.js';
import {isPowerEnabled} from '../lib/power.js';
export default async function(input){if(await isPowerEnabled())await tickStudioBatch(input);}

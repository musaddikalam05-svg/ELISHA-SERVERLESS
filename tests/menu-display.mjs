import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {formatProMenuText,formatMenuUptime} from '../tgcloud/lib/menu_display.js';
const cases=JSON.parse(readFileSync('tests/fixtures/menu-display.json','utf8'));
for(const c of cases.views)assert.equal(formatProMenuText(c.owner,c.snap),c.text);
for(const [seconds,text] of cases.uptime)assert.equal(formatMenuUptime(seconds),text);
console.log(`PASS ${cases.views.length} Python menu display oracles and ${cases.uptime.length} uptime cases`);

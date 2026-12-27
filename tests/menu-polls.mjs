import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {parsePollOrQuizBatch} from '../tgcloud/lib/menu_poll_parser.js';
const cases=JSON.parse(readFileSync('tests/fixtures/menu-polls.json','utf8'));
for(const c of cases)assert.deepEqual(parsePollOrQuizBatch(c.input),c.output);
console.log(`PASS ${cases.length} Python poll-parser fixtures (batch cap, answers, explanation, Unicode and blank-line polls)`);

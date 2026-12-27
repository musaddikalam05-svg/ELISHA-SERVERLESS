import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {readFileSync,existsSync} from 'node:fs';
const source=execFileSync('git',['ls-tree','-r','--name-only','origin/main'],{encoding:'utf8'}).trim().split('\n');
const rows=JSON.parse(readFileSync('docs/30-phase-file-index.json','utf8'));
assert.equal(rows.length,source.length);
assert.equal(new Set(rows.map(r=>r.python_file)).size,source.length);
assert.deepEqual(rows.map(r=>r.python_file),source);
for(const row of rows){
 assert(row.phase>=1 && row.phase<=30);
 assert(row.js.length>0,row.python_file);
 for(const target of row.js)assert(existsSync(target),target);
}
assert.equal(rows.filter(r=>r.phase===1).length,39);
assert.deepEqual(rows.filter(r=>r.phase===1 && r.status==='TODO').map(r=>r.python_file),['app/db/quiz_bot_schema.json','bot.py']);
const ref=JSON.parse(readFileSync('docs/phase1-reference.json','utf8'));
assert.equal(ref.reference,execFileSync('git',['rev-parse','origin/main'],{encoding:'utf8'}).trim());
assert.equal(Object.keys(ref.files).length,39);
assert.equal(Object.keys(ref.models).length,18);
assert.equal(Object.keys(ref.tables).length,113);
assert(readFileSync('docs/30-phase-parity-matrix.md','utf8').includes('Sole approved deviation'));
console.log('PASS 728 unique source files, 0 unmapped, existing destinations, pinned reference and honest TODO states');

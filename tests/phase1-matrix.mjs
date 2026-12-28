import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';

const rows = JSON.parse(readFileSync('docs/30-phase-file-index.json', 'utf8'));
const ref = JSON.parse(readFileSync('docs/phase1-reference.json', 'utf8'));
const matrix = readFileSync('docs/30-phase-parity-matrix.md', 'utf8');
assert(matrix.includes(ref.reference));
const files = rows.map(row => row.python_file);
assert.equal(files.length, 728);
assert.equal(new Set(files).size, files.length);

// The historical commit may not be present in a Serverless-only checkout.
const tree = spawnSync('git', ['ls-tree', '-r', '--name-only', ref.reference], { encoding: 'utf8' });
if (tree.status === 0) assert.deepEqual(files, tree.stdout.trim().split('\n'));
for (const row of rows) {
  assert(row.phase >= 1 && row.phase <= 30);
  assert(row.js.length > 0, row.python_file);
  for (const target of row.js) assert(existsSync(target), target);
}
const phaseOne = rows.filter(row => row.phase === 1);
assert.equal(phaseOne.length, 39);
assert.deepEqual(phaseOne.filter(row => row.status === 'TODO').map(row => row.python_file), ['app/db/quiz_bot_schema.json', 'bot.py']);
assert.equal(Object.keys(ref.files).length, 39);
assert.equal(Object.keys(ref.models).length, 18);
assert.equal(Object.keys(ref.tables).length, 113);
console.log('PASS 728 indexed paths, existing destinations, and pinned Phase 1 snapshot' +
  (tree.status === 0 ? ' with Git tree comparison' : ' with local snapshot only'));

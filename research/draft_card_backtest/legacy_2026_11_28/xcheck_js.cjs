// Fidelity check: run webapp/app.js's exported predictDraft/waitCost on the
// states dumped by xcheck.py and print the results for comparison.
const fs = require('node:fs');
const path = require('node:path');
const app = require(path.join(__dirname, '..', '..', 'webapp', 'app.js'));
const cases = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const out = cases.map(c => ({
  gone: app.predictDraft(c.avail.map(([name, pos]) => ({ name, pos, team: '' })), c.counts, c.start, c.end, c.teams, c.rounds, 'need').map(e => e.name).sort(),
  wc: c.wc.map(([pos, a, b]) => app.waitCost(pos, a, b)),
}));
process.stdout.write(JSON.stringify(out));

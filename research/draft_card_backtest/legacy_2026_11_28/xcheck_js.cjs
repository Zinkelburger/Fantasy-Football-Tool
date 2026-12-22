// Fidelity check: run webapp/app.js's exported predictDraft/waitCost on the
// states dumped by xcheck.py and print the results for comparison.
const fs = require('node:fs');
const path = require('node:path');
// The app.js of commit f1d2bbe: later ones have no waitCost and no wait points.
const appPath = 'webapp/app.js', pinned = new module.constructor(appPath);
pinned._compile(require('node:child_process').execFileSync('git', ['show', `f1d2bbe:${appPath}`],
  { cwd: __dirname, encoding: 'utf8', maxBuffer: 1 << 26 }), appPath);
const app = pinned.exports;
const cases = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const out = cases.map(c => ({
  gone: app.predictDraft(c.avail.map(([name, pos]) => ({ name, pos, team: '' })), c.counts, c.start, c.end, c.teams, c.rounds, 'need').map(e => e.name).sort(),
  wc: c.wc.map(([pos, a, b]) => app.waitCost(pos, a, b)),
}));
process.stdout.write(JSON.stringify(out));

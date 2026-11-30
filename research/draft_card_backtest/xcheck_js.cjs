// Cross-check: run webapp/app.js's real decisionCard() on the states and
// gate configurations dumped by xcheck.py and print each card's top.
// Usage: node xcheck_js.cjs cases.json > tops.json
const fs = require('node:fs');
const path = require('node:path');
const app = require(path.join(__dirname, '..', '..', 'webapp', 'app.js'));

const cases = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const out = { tops: {}, errors: {} };
for (const [cfgName, rules] of Object.entries(cases.rules)) {
  const tops = [];
  for (const st of cases.states) {
    const players = cases.boards[st.year];
    const data = { players, marks: {}, contentHash: 'sha256:xcheck', format: 'STD', rankSources: {} };
    const settings = Object.assign({ slot: st.slot }, cases.settings);
    try {
      const card = app.decisionCard({ picks: st.picks, mine: st.mine }, data, settings, rules);
      tops.push(card.problem ? null : card.top);
    } catch (e) {
      tops.push(null);
      out.errors[cfgName] = String(e && e.stack || e);
    }
  }
  out.tops[cfgName] = tops;
}
process.stdout.write(JSON.stringify(out));

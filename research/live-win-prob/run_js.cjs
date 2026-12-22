/* Run a live.js over recorded matchup states and print its percentages.
 *   node run_js.cjs <live.js> <ingame.json> <states.jsonl> <old|new> <sims> [mean column]
 * One output line per input line: a JSON array of win probabilities. */
"use strict";
const fs = require("fs"), readline = require("readline");
const [, , js, par, states, kind, sims, col] = process.argv;
let src = fs.readFileSync(js, "utf8");
if (kind === "old") src = src.replace(/const SIMS = \d+;/, `const SIMS = ${Number(sims)};`);
/* a plain function, not a vm context: Math.* lookups there are ~10x slower */
const Live = new Function("location", "Provider", "Copy", `${src}\nreturn Live;`)({ hostname: "" }, {}, {});
const M = Live._model;
M.setParams(JSON.parse(fs.readFileSync(par, "utf8")));
readline.createInterface({ input: fs.createReadStream(states) }).on("line", (line) => {
  const d = JSON.parse(line);
  const mean = d.players[col || "m0"];
  const P = d.players.pos.map((pos, i) => ({
    pos, team: d.players.team[i], gameId: d.players.game[i], secLeft: d.players.sec[i], ot: 0,
    started: d.players.started[i], scored: d.players.scored[i], oppPts: d.players.opp[i], lead: d.players.lead[i],
    proj: mean[i], playable: true, fmt: d.fmt,
  }));
  const out = d.pairs.map(([a, b]) => {
    const w = M.winProbability(a.map(i => P[i]), b.map(i => P[i]), Number(sims));
    return kind === "old" ? w.raw : w.p;
  });
  console.log(JSON.stringify(out));
});

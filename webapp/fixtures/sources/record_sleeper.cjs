#!/usr/bin/env node
// Record a Sleeper draft as a test fixture, with everything that identifies
// people or the league removed. Read-only calls to Sleeper's public API.
//
//   node webapp/fixtures/sources/record_sleeper.cjs <draft link or id> out.json
//   node webapp/fixtures/sources/record_sleeper.cjs <draft link or id> out.json --watch
//
// --watch reads every 10 s until the draft completes and prints when each
// pick appeared: run it during a mock draft and compare with the room to
// measure how far the public API runs behind (never measured so far).
const fs = require('node:fs');
const D = require('../../draft-sources.js');

// Keeps an allowlist of fields; ids of users, league and draft, names,
// avatars and chat never reach the file.
function strip(raw) {
  const d = raw.draft;
  const settings = Object.fromEntries(Object.entries(d.settings).filter(([k]) => /^(teams|rounds|reversal_round|pick_timer|slots_)/.test(k)));
  return {
    draft: { draft_id: '1', type: d.type, status: d.status, season: d.season, settings,
      slot_to_roster_id: d.slot_to_roster_id || null, metadata: { scoring_type: (d.metadata || {}).scoring_type || null } },
    picks: (raw.picks || []).map(p => ({ pick_no: p.pick_no, round: p.round, draft_slot: p.draft_slot, roster_id: p.roster_id,
      is_keeper: p.is_keeper, player_id: p.player_id, metadata: Object.fromEntries(['first_name', 'last_name', 'position', 'team']
        .map(k => [k, (p.metadata || {})[k]])) })),
    traded: (raw.traded || []).map(t => ({ round: t.round, roster_id: t.roster_id, owner_id: t.owner_id, previous_owner_id: t.previous_owner_id })),
    league: raw.league ? { roster_positions: raw.league.roster_positions,
      scoring_settings: Object.fromEntries(['rec', 'bonus_rec_te', 'pass_td'].filter(k => k in (raw.league.scoring_settings || {}))
        .map(k => [k, raw.league.scoring_settings[k]])) } : null,
  };
}
module.exports = { strip };

async function main() {
  const [ref, out] = process.argv.slice(2);
  const id = D.sleeper.parseRef(ref);
  if (!id || !out) { console.error('usage: record_sleeper.cjs <draft link or id> out.json [--watch]'); process.exit(2); }
  const get = async p => {
    const r = await fetch('https://api.sleeper.app/v1' + p);
    if (!r.ok) throw new Error(`${p.split('/')[1]}: HTTP ${r.status}`);
    return r.json();
  };
  const seen = new Set();
  for (;;) {
    const draft = await get(`/draft/${id}`);
    const picks = await get(`/draft/${id}/picks`);
    const traded = await get(`/draft/${id}/traded_picks`);
    const league = draft.league_id ? await get(`/league/${draft.league_id}`).catch(() => null) : null;
    fs.writeFileSync(out, JSON.stringify(strip({ draft, picks, traded, league })) + '\n');
    for (const p of picks) {
      if (seen.has(p.pick_no)) continue;
      seen.add(p.pick_no);
      console.log(new Date().toISOString().slice(11, 19), `pick ${p.pick_no}`, p.metadata.first_name, p.metadata.last_name);
    }
    if (!process.argv.includes('--watch') || draft.status === 'complete') break;
    await new Promise(r => setTimeout(r, 10000));
  }
}
if (require.main === module) main().catch(e => { console.error(e.message); process.exit(1); });

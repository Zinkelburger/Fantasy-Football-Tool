// Drives the real draft-day page (commit 84bc6ab) in headless Chrome at each of
// the owner's 16 turns and prints what it showed. Offline; writes nothing.
//   mkdir OLD && git archive 84bc6ab webapp | tar x -C OLD
//   node research/season-review-2026/draft_forensics/replay_draftday_tool.cjs OLD
const { chromium } = require('../../../node_modules/playwright');
const { spawn } = require('child_process'); const fs=require('fs');
const picks=require('../../../webapp/fixtures/draft_2026_picks.json').picks;
const mine=[11,14,35,38,59,62,83,86,107,110,131,134,155,158,179,182];
(async()=>{
 const srv=spawn('python3',['-m','http.server','8199','--bind','127.0.0.1','--directory',require('path').resolve(process.argv[2])],{stdio:'ignore'});
 await new Promise(r=>setTimeout(r,800));
 const b=await chromium.launch({executablePath:fs.existsSync('/usr/bin/google-chrome')?'/usr/bin/google-chrome':undefined});
 const out=[];
 for(const m of mine){
  const ctx=await b.newContext({viewport:{width:1600,height:1000}}); const p=await ctx.newPage();
  await p.route('**/*',r=>r.request().url().startsWith('http://127.0.0.1:8199')&&!r.request().url().includes('/api/')?r.continue():r.abort());
  await p.addInitScript(()=>{localStorage.setItem('ffda.settings',JSON.stringify({useClaudeCode:false,draftSlot:11,numRounds:16,numTeams:12}))});
  await p.goto('http://127.0.0.1:8199/webapp/'); await p.locator('#player-tbody tr[data-name]').first().waitFor();
  const before=picks.slice(0,m-1).map(x=>x.player), ros=picks.filter(x=>mine.includes(x.overall)&&x.overall<m).map(x=>x.player);
  await p.evaluate(d=>window.postMessage({source:'ffda-ext',type:'state',data:d},'*'),{picked_players:{site:'espn',players:before},roster_players:{site:'espn',players:ros}});
  await p.waitForTimeout(500);
  const t=async s=>(await p.locator(s).count())?(await p.locator(s).first().innerText()).replace(/\s+/g,' ').trim():null;
  const def={activeTab:await t('#tab-strip .tab.active'),boardVisible:await p.locator('#board-view').isVisible(),counter:await t('#pick-counter'),guide:await t('#round-guide'),need:await t('#team-panel'),count:await t('#player-count'),
   top:await p.$$eval('#player-tbody tr[data-name]',e=>e.slice(0,12).map(x=>x.innerText.replace(/\s+/g,' ')))};
  await p.locator('#tab-strip .tab',{hasText:'Draft Board'}).click();
  const outlookBefore=await t('#board-outlook');
  await p.locator('#btn-predict').click(); await p.waitForTimeout(150);
  const outlook=await t('#board-outlook .ol-suggest'); const rows=await p.$$eval('#board-outlook table tr',e=>e.map(x=>x.innerText.replace(/\s+/g,' ')));
  out.push({pick:m,took:picks[m-1].player,def,outlookBefore,outlook,rows}); await ctx.close();
 }
 await b.close(); srv.kill();
 for(const o of out){console.log('\n###',o.pick,o.took,'|',o.def.activeTab,o.def.boardVisible,o.def.counter,o.def.count);console.log(' guide:',o.def.guide);console.log(' need:',o.def.need);console.log(' outlookBefore:',o.outlookBefore);console.log(' SUGGEST:',o.outlook);o.rows.forEach(r=>console.log('   ',r));if(o.pick<=62)console.log('  top:',o.def.top.slice(0,8).join(' || '))}
})();

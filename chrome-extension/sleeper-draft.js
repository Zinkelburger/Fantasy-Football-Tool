// Sleeper Draft Assistant functionality

function debounce(fn, wait) {
  let timer = null;
  return function () {
    clearTimeout(timer);
    timer = setTimeout(fn, wait);
  };
}

// Which draft this is, from the address bar: with it the app can also read
// the draft from Sleeper's public API, which gives real pick numbers.
function sendSleeperDraftId() {
  const path = typeof location !== 'undefined' ? location.pathname : '';
  const m = /\/draft\/nfl\/(\d{6,20})/.exec(path);
  if (m) sendDataToServer({ site: 'sleeper', type: 'draft_source', draftId: m[1] });
}

function extractSleeperAvailablePlayers() {
  sendSleeperDraftId();
  const playerElements = document.querySelectorAll('.player-rank-item2 .name-wrapper');
  const playerNames = Array.from(playerElements).map(el => {
    return el.childNodes[0].textContent.trim();
  });
  if (playerNames.length > 0) {
    sendDataToServer({ site: 'sleeper', type: 'available_players', players: playerNames });
  }
}

// Position next to a roster name, read defensively (v1.6.0). UNVERIFIED: the
// roster panel's markup for positions was never saved; confirm in a mock
// draft. A name whose position cannot be read gets none, never a guess.
const SLEEPER_POS_SELECTORS = ['.position', '.pos', '[class*="position" i]', '[class*="pos" i]'];
let sleeperPosLogged = false;

function normSleeperPos(text) {
  const t = String(text == null ? '' : text).trim().toUpperCase();
  const m = /^(QB|RB|WR|TE|K|D\/ST|DST|DEF)$/.exec(t);
  if (!m) return null;
  return (m[1] === 'D/ST' || m[1] === 'DST' || m[1] === 'DEF') ? 'DST' : m[1];
}

// The one position token in a text ("RB - ATL", "WR"), or null.
function sleeperPosFromText(text, name) {
  let t = String(text || '');
  if (name) t = t.split(name).join(' ');
  const found = new Set();
  for (const tok of t.split(/[\s,|·•()[\]–—-]+/)) {
    if (!tok || tok !== tok.toUpperCase()) continue;
    const p = normSleeperPos(tok);
    if (p) found.add(p);
  }
  return found.size === 1 ? Array.from(found)[0] : null;
}

function sleeperRosterPos(el, name) {
  let row = null;
  try { row = typeof el.closest === 'function' ? el.closest('.player-data') : null; } catch (e) { row = null; }
  row = row || el.parentElement || null;
  if (!row || typeof row.querySelector !== 'function') return null;
  for (const sel of SLEEPER_POS_SELECTORS) {
    let node = null;
    try { node = row.querySelector(sel); } catch (e) { node = null; }
    if (!node || node === el) continue;
    const p = normSleeperPos(node.textContent) || sleeperPosFromText(node.textContent, name);
    if (p) {
      if (!sleeperPosLogged) { sleeperPosLogged = true; console.log(`[ffda:sleeper] roster positions via "${sel}"`); }
      return p;
    }
  }
  return null;
}

function extractSleeperRosterPlayers() {
    const playerElements = Array.from(document.querySelectorAll('.player-data .name'));
    const playerNames = playerElements.map(el => el.textContent.trim());
    if (playerNames.length > 0) {
        const payload = { site: 'sleeper', type: 'roster_players', players: playerNames };
        const positions = {};
        playerElements.forEach((el, i) => {
          const pos = sleeperRosterPos(el, playerNames[i]);
          if (pos) positions[playerNames[i]] = pos;
        });
        if (Object.keys(positions).length) payload.positions = positions;
        sendDataToServer(payload);
    }
}

function startObserverFor(selector, callback) {
  const targetNode = document.querySelector(selector);

  // Only start the observer if the target element actually exists on the page.
  if (targetNode) {
    // Run the callback once immediately to get the initial data.
    callback();

    // Create an observer that will run the callback whenever the target's
    // children change, debounced so a burst of mutations costs one scrape.
    const observer = new MutationObserver(debounce(callback, 250));
    observer.observe(targetNode, { childList: true, subtree: true });
    console.log(`Observer started for: ${selector}`);
  } else {
    // If the element isn't found, wait a bit and try again. Modern apps need time to load.
    setTimeout(() => startObserverFor(selector, callback), 1000);
  }
}

function initializeSleeperDraft() {
    sendSleeperDraftId();
    // For Sleeper, we use the targeted observers.
    startObserverFor('.player-rank-list', extractSleeperAvailablePlayers);
    startObserverFor('.draft-roster2-teams', extractSleeperRosterPlayers);
    console.log('Sleeper draft assistant initialized');
}

// Auto-initialize when script loads
initializeSleeperDraft();
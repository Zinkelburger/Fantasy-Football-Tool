// Capture a draft room so its scraper can be written and tested, on every
// site this extension runs on, WITHOUT the names in it.
//
// From the draft page's own console (no context switching needed: the event
// crosses into this script):
//   document.dispatchEvent(new Event('ffda-snapshot'))   downloads the room's markup
//   document.dispatchEvent(new Event('ffda-diag'))       prints the panels that look like pick lists
// (window.ffdaSnapshot() / window.ffdaDiag() do the same in the extension's
// console context.)
//
// Redaction: every word that is not in the short list below becomes a
// made-up word of the same shape ("Bijan Robinson" -> "Vabac Vabadaba"),
// the same word always the same way within one capture, so a player can still
// be followed from the ticker to the roster. That covers players, managers,
// teams, leagues and chat alike: nothing has to be recognised to be hidden.
// Numbers of 5 or more digits (league, team and player ids) become made-up
// numbers. Short numbers, positions, NFL teams and draft-room words stay,
// because the selectors are found by them. Class and id attributes stay
// (long numbers in them replaced); scripts, styles, form values, comments
// and every attribute not listed are dropped.

function ffdaRedactor() {
  const KEEP = new Set(('qb rb wr te k pk dst d st def flex op bn be ir bench ' +
    'ari atl bal buf car chi cin cle dal den det gb hou ind jax jac kc lac lar lv mia min ne no nyg nyj phi pit sea sf tb ten was wsh fa ' +
    'round rd rnd pick picks pk overall of on the clock you your are is up next my team teams roster queue available drafted draft ' +
    'results result history board player players position pos bye adp proj rank pts autopick auto timer time left paused complete ' +
    'st nd rd th r p am pm q o ppr half standard superflex snake linear auction keeper').split(' '));
  const words = new Map();
  const ids = new Map();
  const syllables = ['ba', 'ca', 'da', 'fa', 'ga', 'la', 'ma', 'na', 'ra', 'sa'];
  function word(w) {
    const key = w.toLowerCase();
    if (KEEP.has(key)) return w;
    if (!words.has(key)) {
      words.set(key, 'va' + String(words.size).split('').map(d => syllables[Number(d)]).join(''));
    }
    const fake = words.get(key);
    if (w.length > 1 && w === w.toUpperCase()) return fake.toUpperCase();
    return w[0] === w[0].toUpperCase() ? fake[0].toUpperCase() + fake.slice(1) : fake;
  }
  function id(n) {
    if (!ids.has(n)) ids.set(n, String(90000 + ids.size));
    return ids.get(n);
  }
  // Letters of any script, so an accented or non-Latin name is a word too.
  const text = s => String(s == null ? '' : s).replace(/\p{Extended_Pictographic}/gu, '*').replace(/\d{5,}/g, id).replace(/\p{L}[\p{L}\p{M}]*/gu, word);
  // Class names and ids are the site's own code: only long numbers go.
  const code = s => String(s == null ? '' : s).replace(/\d{5,}/g, id);
  // The path shape of a link ("/x/90001/players/90002"), never its host or query values.
  const link = s => {
    const path = String(s || '').replace(/^[a-z]+:(\/\/[^/]*)?/i, '').replace(/[?#].*$/, '');
    return path.split('/').map(p => (/^(players?|nfl|full|headshots?|teams?|draft|football|images?|img|i|\d{5,}\.(png|jpg|webp))$/i.test(p) ? code(p) : text(p))).join('/');
  };
  return { text, code, link };
}

const FFDA_DROP = 'script, noscript, style, iframe, link, meta, svg, canvas, video, object, template';

// A redacted copy of `root` as HTML text. Builds new markup from a list of
// what may stay, so an attribute nobody thought of is dropped, not leaked.
function ffdaRedactedHtml(root, r) {
  const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
  const isDropped = el => typeof el.matches === 'function' && el.matches(FFDA_DROP);
  const walk = node => {
    if (node.nodeType === 3) return esc(r.text(node.nodeValue));
    if (node.nodeType !== 1 || isDropped(node)) return '';
    const tag = node.tagName.toLowerCase();
    let attrs = '';
    for (const a of Array.from(node.attributes || [])) {
      const n = a.name.toLowerCase();
      let v = null;
      if (n === 'class' || n === 'id' || n === 'role' || n === 'type') v = r.code(a.value);
      else if (n === 'href' || n === 'src') v = r.link(a.value);
      else if (n.startsWith('data-') || n.startsWith('aria-') || n === 'title' || n === 'alt') v = r.text(a.value);
      if (v !== null) attrs += ` ${n}="${esc(v)}"`;
    }
    if (tag === 'textarea') return `<textarea${attrs}></textarea>`;
    const inside = Array.from(node.childNodes || []).map(walk).join('');
    return /^(img|input|br|hr|source|wbr|area|col)$/.test(tag) ? `<${tag}${attrs}>` : `<${tag}${attrs}>${inside}</${tag}>`;
  };
  return walk(root);
}

// The panels whose class or id smells like a pick list, a redacted preview each.
function ffdaDiagLines(root, r, max = 80) {
  const smells = /pick|draft|result|roster|team|player|queue|history|clock/;
  const seen = new Set();
  const out = [];
  for (const el of root.querySelectorAll('[class], [id]')) {
    const cls = typeof el.className === 'string' ? el.className : (el.className && el.className.baseVal) || '';
    const key = r.code(`${el.tagName}.${cls}#${el.id}`);
    if (seen.has(key) || !smells.test(`${cls} ${el.id}`.toLowerCase())) continue;
    seen.add(key);
    const text = (el.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 120);
    if (text) out.push(`${key} :: ${r.text(text)}`);
    if (out.length >= max) break;
  }
  return out;
}

if (typeof window !== 'undefined' && typeof document !== 'undefined') {
  window.ffdaSnapshot = function () {
    const html = '<!doctype html>\n' + ffdaRedactedHtml(document.documentElement, ffdaRedactor());
    const site = (location.hostname.split('.').slice(-2)[0] || 'site').replace(/sports$/, '');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([html], { type: 'text/html' }));
    a.download = `${site}-draft-room-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, '')}.html`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    console.log(`[ffda] snapshot saved (${Math.round(html.length / 1024)} KB), names replaced`);
  };
  window.ffdaDiag = function () {
    const lines = ffdaDiagLines(document, ffdaRedactor());
    console.log('=== ffda diagnostic, names replaced (paste this back to fix selectors) ===\n' + lines.join('\n'));
    return `${lines.length} candidate panels printed`;
  };
  document.addEventListener('ffda-snapshot', () => window.ffdaSnapshot());
  document.addEventListener('ffda-diag', () => window.ffdaDiag());
}

/* Used by both the background worker and the offline reader. */
(() => {
  'use strict';
  const fold = value => String(value ?? '').normalize('NFKD').replace(/\p{M}/gu, '')
    .trim().replace(/\s+/g, ' ').toLowerCase();
  const words = value => value.split(/[^\p{L}\p{N}]+/u).filter(Boolean);
  // Keep the best match first, then reserve space for the best hit of each
  // other kind. A shared family name can otherwise fill the preview alone.
  function preview(found, counts, limit) {
    const page = [], seen = new Set();
    let reserved = Math.min(limit, Object.keys(counts).length);
    for (const hit of found) {
      if (page.length >= limit) break;
      const kind = hit.row.entry.k;
      if (!seen.has(kind)) {
        seen.add(kind);
        reserved--;
      } else if (page.length >= limit - reserved) continue;
      page.push(hit);
    }
    return page;
  }
  function prepare(rows) {
    const profiles = new Map(rows.filter(r => r.k === 'identity').map(r => [r.u, r]));
    const index = [];
    for (const entry of rows) {
      if (!entry.t || !entry.u || entry.k === 'identity') continue;
      const profile = profiles.get(entry.u);
      const title = fold(entry.t);
      // Compact identity entries may supply only names or only identifiers.
      const ids = (Array.isArray(profile?.ids) ? profile.ids : []).map(fold);
      const aliases = (Array.isArray(profile?.names) ? profile.names : []).map(fold).filter(n => n !== title);
      const all = fold([entry.t, entry.s, entry.q, ...ids, ...aliases].join(' '));
      index.push({entry, title, ids, aliases, all, tokens: words(title)});
    }
    return ({text, kinds, limit = Infinity, offset = 0, mixed = false}) => {
      const q = fold(text), terms = words(q);
      const found = [], counts = {};
      if (terms.length) for (const row of index) {
        if (kinds.length && !kinds.includes(row.entry.k)) continue;
        if (!terms.every(t => row.all.includes(t))) continue;
        const score = row.ids.includes(q) ? 0 :
          row.title === q || row.aliases.includes(q) ? 1 :
          row.title.startsWith(q) ? 2 :
          terms.every(t => row.tokens.some(token => token.startsWith(t))) ? 3 :
          terms.every(t => row.title.includes(t)) ? 4 : 5;
        found.push({score, row});
        counts[row.entry.k] = (counts[row.entry.k] || 0) + 1;
      }
      found.sort((a,b) => a.score - b.score || a.row.title.localeCompare(b.row.title));
      // Only the visible page crosses the worker boundary.
      const page = mixed && !kinds.length && !offset && found.length > limit
        ? preview(found, counts, limit) : found.slice(offset,offset+limit);
      return {total: found.length, counts, matches: page.map(({row}) => row.entry)};
    };
  }
  if (typeof importScripts === 'function' && typeof document === 'undefined') {
    // The same classic data scripts can run from disk on the main thread.
    globalThis.window = globalThis;
    importScripts('../data/navigation.js', '../data/search-index.js', '../data/search-records.js');
    const run = prepare([...window.GENEALOGY_SEARCH_INDEX, ...window.GENEALOGY_NAVIGATION,
                         ...window.GENEALOGY_SEARCH_RECORDS]);
    globalThis.onmessage = ({data}) => postMessage({id:data.id, ...run(data)});
  } else if (typeof module !== 'undefined' && module.exports) {
    module.exports = prepare;
  } else {
    window.GenealogySearch = prepare;
  }
})();

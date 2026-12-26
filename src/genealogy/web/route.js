/* Only the build can choose a destination. Keep searches and view state. */
(() => {
  const url = new URL(document.querySelector('main a').href);
  const incoming = new URLSearchParams(location.search);
  // Keep the preset filters from a directory link, allow explicit overrides
  // and preserve repeated values such as several regional selections.
  for (const key of new Set(incoming.keys())) url.searchParams.delete(key);
  for (const [key, value] of incoming) url.searchParams.append(key, value);
  if (location.hash) url.hash = location.hash;
  // The public One Tree family link opens the ancestor/descendant view.
  // A lens requests an older focused atlas and keeps its own parameters.
  if (url.pathname.endsWith('/tree.html')) {
    const hash = new URLSearchParams(url.hash.slice(1));
    const get = key => hash.get(key) || incoming.get(key);
    if (get('view') === 'family' && !get('lens')) {
      hash.set('view', 'hourglass');
      for (const [key, value] of [['up','4'], ['down','auto'], ['siblings','1']]) {
        if (!get(key)) hash.set(key, value);
      }
      url.hash = hash;
    }
  }
  location.replace(url.href);
})();

/* Only the build can choose a destination. Keep searches and view state. */
(() => {
  const url = new URL(document.querySelector('main a').href);
  const incoming = new URLSearchParams(location.search);
  // Keep the preset filters from a directory link, allow explicit overrides
  // and preserve repeated values such as several regional selections.
  for (const key of new Set(incoming.keys())) url.searchParams.delete(key);
  for (const [key, value] of incoming) url.searchParams.append(key, value);
  if (location.hash) url.hash = location.hash;
  location.replace(url.href);
})();

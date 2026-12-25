/* Only the build can choose a destination. Keep searches and view state. */
(() => {
  const url = new URL(document.querySelector('main a').href);
  url.search = location.search;
  if (location.hash) url.hash = location.hash;
  location.replace(url.href);
})();

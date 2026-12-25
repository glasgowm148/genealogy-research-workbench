/* Shared offline reader controls. Generated links are relative to the project root. */
(() => {
  'use strict';
  const nav = window.GENEALOGY_NAVIGATION || [];
  const page = JSON.parse(document.getElementById('site-data').textContent);
  const root = page.site?.root || '';
  const base = new URL(root || './', location.href);
  const current = location.pathname.slice(base.pathname.length) || 'index.html';
  const view = document.body.dataset.view;
  const node = (tag, value, cls) => {
    const el = document.createElement(tag);
    if (value != null) el.textContent = value;
    if (cls) el.className = cls;
    return el;
  };
  const anchor = (url, title, cls) => {
    const a = node('a', title, cls);
    a.setAttribute('href', url);
    return a;
  };
  const fold = value => String(value ?? '').normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase();
  const storage = {
    key: key => 'genealogy-workbench-' + key + ':' + base.href,
    get(key, fallback) {
      try { return JSON.parse(localStorage.getItem(this.key(key))) ?? fallback; }
      catch (_) { return fallback; }
    },
    set(key, value) {
      try {localStorage.setItem(this.key(key), JSON.stringify(value)); return true;}
      catch (_) {return false;}
    }
  };
  function saveQuery(values) {
    const url = new URL(location.href);
    for (const [key, value] of Object.entries(values)) {
      if (value === undefined || value === null || value === '') url.searchParams.delete(key);
      else url.searchParams.set(key, value);
    }
    // Some browsers restrict history updates for local files.
    try {if (url.href !== location.href) history.replaceState(history.state, '', url.href);}
    catch (_) { /* Controls work even when an address cannot be saved. */ }
  }
  function download(filename, text, type = 'application/json') {
    const url = URL.createObjectURL(new Blob([text], {type}));
    const a = anchor(url, filename);
    a.download = filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  function select(options) {
    const el = node('select');
    for (const [value, label] of options) el.add(new Option(label, value));
    return el;
  }
  function field(label, input) {
    const el = node('label', label);
    el.append(input);
    return el;
  }
  function pager(label, move) {
    const element = node('nav', null, 'reader-pager');
    element.setAttribute('aria-label', label);
    const prev = node('button', '← Previous'), next = node('button', 'Next →'), display = node('span');
    prev.type = next.type = 'button';
    element.append(prev, display, next);
    let page = 0;
    prev.onclick = () => move(page - 1);
    next.onclick = () => move(page + 1);
    return {element, update(index, pages) {
      page = index;
      element.hidden = pages < 2;
      prev.disabled = page <= 0;
      next.disabled = page >= pages - 1;
      display.textContent = `Page ${page + 1} of ${pages}`;
    }};
  }
  // The notebook and offline search reuse an in-flight script. A failed
  // request is removed so the next attempt can recover a missing file.
  const requests = new Map();
  function loadScript(name, property, valid = Array.isArray) {
    if (valid(window[property])) return Promise.resolve(window[property]);
    if (!requests.has(name)) requests.set(name, new Promise((resolve, reject) => {
      const script = node('script');
      const fail = () => {
        script.remove();
        requests.delete(name);
        reject(new Error('Unable to load ' + name));
      };
      script.src = root + name + '.js';
      script.onload = () => valid(window[property]) ? resolve(window[property]) : fail();
      script.onerror = fail;
      document.head.append(script);
    }));
    return requests.get(name);
  }
  async function readIndex(records = true, partial = false) {
    const [primary, extra] = await Promise.allSettled([
      loadScript('data/search-index', 'GENEALOGY_SEARCH_INDEX'),
      records ? loadScript('data/search-records', 'GENEALOGY_SEARCH_RECORDS') : []
    ]);
    const missing = primary.status !== 'fulfilled' || extra.status !== 'fulfilled';
    if (missing && !partial) throw new Error('Search index is incomplete');
    const rows = [...(primary.value || []), ...nav, ...(extra.value || [])];
    rows.partial = missing;
    return rows;
  }
  function searchClient(show, failure) {
    let worker, timer, ready, latest, serial = 0;
    let background = window.GENEALOGY_SEARCH_SIZE > 1500 &&
      /^https?:$/.test(location.protocol) && typeof Worker === 'function';
    function stop() {
      clearTimeout(timer);
      worker?.terminate();
      worker = null;
    }
    async function local(request) {
      try {
        ready ??= Promise.all([
          loadScript('assets/search', 'GenealogySearch', fn => typeof fn === 'function'),
          readIndex(true, true)
        ]).then(([prepare, rows]) => ({run:prepare(rows), partial:rows.partial}));
        const {run, partial} = await ready;
        if (request.id !== serial) return;
        if (partial) ready = null;
        show({...run(request), partial});
      } catch (_) {
        ready = null;
        if (request.id === serial) failure();
      }
    }
    function fallback() {
      stop();
      background = false;
      if (latest?.id === serial) local(latest);
    }
    function query(values) {
      latest = {...values, id:++serial};
      if (!background) return local(latest);
      try {
        if (!worker) {
          worker = new Worker(root + 'assets/search.js');
          worker.onmessage = ({data}) => {
            if (data.id !== serial) return;
            clearTimeout(timer);
            timer = setTimeout(stop, 30000);
            show(data);
          };
          worker.onerror = event => {event.preventDefault(); fallback();};
          worker.onmessageerror = fallback;
        }
        clearTimeout(timer);
        timer = setTimeout(fallback, 10000);
        worker.postMessage(latest);
      } catch (_) {fallback();}
    }
    function cancel() {
      ++serial;
      latest = null;
      if (worker) {
        clearTimeout(timer);
        timer = setTimeout(stop, 15000);
      }
    }
    window.addEventListener('pagehide', () => {cancel(); stop();});
    return {query, cancel};
  }

  window.GenealogyReader = {readIndex, searchClient, node, anchor, fold, select, field, pager, download, storage, saveQuery, base, root, current, nav};
  const icon = (key, path = window.GENEALOGY_ICONS?.[key]) => {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('class', 'nav-icon');
    svg.setAttribute('viewBox', '0 0 20 20');
    svg.setAttribute('aria-hidden', 'true');
    const d = document.createElementNS(svg.namespaceURI, 'path');
    d.setAttribute('d', path || 'M4 10h12M10 4l6 6-6 6');
    svg.append(d);
    return svg;
  };
  function rail() {
    const sidebar = document.querySelector('.site-sidebar');
    const header = document.querySelector('.site-header');
    const links = sidebar.querySelector('nav');
    const group = key => links.querySelector(`[data-group="${key}"]`);
    const block = key => group(key).closest('.nav-section') || group(key);
    const home = links.querySelector('.nav-home');
    const rename = (a, label, path) => {
      a.title = label;
      a.setAttribute('aria-label', label);
      a.replaceChildren(icon(a.dataset.group || 'home', path), node('span', label));
    };
    rename(home, 'Home');
    for (const [key, title] of [['people','People'],['family','Family tree'],['places','Families & places'],
                                ['records','Records & sources'],['research','Research'],['about','About']]) {
      rename(group(key), title);
    }
    group('places').setAttribute('href', root + 'branches.html');
    group('records').setAttribute('href', root + 'sources.html');
    group('about').setAttribute('href', root + 'about.html');
    block('family').before(block('places'));
    const quick = (path, after, drawing) => {
      const record = nav.find(r => r.u === path);
      if (!record) return;
      const a = anchor(root + path, record.t, 'nav-group nav-direct');
      rename(a, record.t, drawing);
      if (view === record.v || (record.v === 'dna' && ['branch-comparison','branch-priorities','paternal-timeline'].includes(view))) {
        a.classList.add('is-active');
      }
      block(after).after(a);
    };
    quick('dna.html', 'family', 'M5 2c0 9 10 7 10 16M15 2C15 11 5 9 5 18M6 4h8M7 7h6M7 13h6M6 16h8');
    quick('findings.html', 'research', 'M4 4h12v13H4zM7 2v4M13 2v4M4 8h12M7 11h3M7 14h6');
    // The page already includes its current section. Keep those links and
    // generate other menus only when opened, including saved catalogue views.
    const disclosures = [];
    for (const [key, entries] of Object.entries(window.GENEALOGY_SECTIONS || {})) {
      const link = group(key);
      if (!link || !entries.length) continue;
      const here = link.closest('.nav-section');
      const section = here || node('div');
      if (!here) {
        link.before(section);
        section.append(link);
      }
      section.classList.add('nav-cluster');
      const open = node('button', null, 'nav-disclosure');
      const list = section.querySelector('ul') || node('ul');
      list.id = 'nav-' + key;
      open.type = 'button';
      open.setAttribute('aria-controls', list.id);
      open.append(icon('', 'M5 8l5 5 5-5'));
      link.after(open);
      if (!here) section.append(list);
      function display(expanded) {
        if (expanded && !list.children.length) for (const [url,title] of entries) {
          const li = node('li');
          li.append(anchor(root + url, title));
          list.append(li);
        }
        list.hidden = !expanded;
        open.setAttribute('aria-expanded', String(expanded));
        open.setAttribute('aria-label', (expanded ? 'Hide ' : 'Show ') + link.title + ' links');
      }
      open.onclick = () => display(list.hidden);
      open.onkeydown = event => {
        if (event.key === 'ArrowDown') {
          event.preventDefault(); display(true); list.querySelector('a')?.focus();
        }
      };
      section.addEventListener('keydown', event => {
        if (event.key === 'Escape' && !list.hidden && !sidebar.classList.contains('menu-open')) {
          event.preventDefault(); display(false); open.focus();
        }
      });
      display(Boolean(here));
      disclosures.push(() => display(Boolean(here)));
    }
    const resetSections = () => disclosures.forEach(reset => reset());
    matchMedia('(max-width:640px)').addEventListener('change',resetSections);
    sidebar.addEventListener('menuclosed',resetSections);
    const toggle = node('button', null, 'rail-toggle');
    toggle.type = 'button';
    toggle.setAttribute('aria-controls', 'site-sidebar');
    toggle.append(icon('', 'M2 5h16M2 10h16M2 15h16'));
    header.prepend(toggle);
    const tablet = matchMedia('(max-width:1199px)');
    function apply(collapsed) {
      document.body.classList.toggle('rail-folded', collapsed);
      const title = collapsed ? 'Expand site navigation' : 'Collapse site navigation';
      toggle.setAttribute('aria-expanded', String(!collapsed));
      toggle.setAttribute('aria-label', title);
      toggle.title = title;
    }
    function sync() {apply(storage.get('narrow-rail', tablet.matches) === true);}
    toggle.onclick = () => {
      const collapsed = !document.body.classList.contains('rail-folded');
      apply(collapsed);
      storage.set('narrow-rail', collapsed);
    };
    sync();
    tablet.addEventListener('change', sync);
    const stamp = header.querySelector('.build-stamp');
    if (stamp) {
      const a = anchor(root + 'status.html', null);
      a.append(...stamp.childNodes);
      stamp.append(a);
    }
    const brand = sidebar.querySelector('.site-brand');
    brand.setAttribute('aria-label', brand.querySelector('.brand-name').textContent + ' home');
  }

  function selectedPerson() {
    const id = document.body.dataset.personId;
    const from = new URLSearchParams(location.search).get('fromPerson');
    const crumb = document.querySelector('.site-breadcrumb ol');
    if (!id && from && /^[0-9a-f]{64}$/.test(from)) {
      const back = node('li');
      back.append(anchor(root + 'people/p-' + from + '.html', 'Back to biography'));
      crumb.prepend(back);
    }
    if (!id) return;
    const title = document.querySelector('main h1').textContent;
    const band = node('div', null, 'selected-person');
    const label = node('p', 'Selected person ', 'eyebrow');
    label.append(node('strong', title));
    const tabs = node('nav');
    tabs.setAttribute('aria-label', 'Explore this person');
    const query = encodeURIComponent(id);
    const origin = current.slice('people/p-'.length, -5);
    const entries = [['#main-content','Overview'],['#family-heading','Family'],
      ['advanced-map.html?person=' + query,'Map'],['timeline.html?person=' + query,'Life events'],
      ['records.html?person=' + query,'Records'],['tree.html#view=hourglass&person=' + query,'Family tree']];
    if (document.querySelector('.dossier-hero a[href*="/dna/"]')) entries.push(['tree.html#view=dna&person=' + query,'DNA']);
    for (const [href, text] of entries) {
      const url = href.startsWith('#') ? href : root + href + (href.includes('?') ? '&fromPerson=' + origin : '');
      tabs.append(anchor(url, text));
    }
    const all = anchor(root + 'catalogue.html', 'Show everyone', 'button');
    band.append(label, all, tabs);
    document.querySelector('.site-header').after(band);
  }

  function corrections() {
    if (view !== 'corrections') return;
    const main = document.querySelector('main');
    const form = node('form', '', 'correction-outline');
    form.append(node('h2', 'Prepare your message'));
    const lines = [];
    for (const label of ['Person and page address', 'Suggested correction', 'Source, date and reference']) {
      const input = node('textarea');
      input.rows = 3;
      lines.push([label, input]);
      form.append(field(label, input));
    }
    const copy = node('button', 'Copy the outline');
    const status = node('p');
    status.setAttribute('role', 'status');
    const output = node('textarea');
    output.readOnly = true;
    output.hidden = true;
    output.rows = 8;
    output.setAttribute('aria-label', 'Message to copy');
    form.append(copy, status, output);
    form.onsubmit = async e => {
      e.preventDefault();
      const message = lines.map(([k,v]) => k + '\n' + v.value.trim()).join('\n\n');
      output.value = message;
      try {
        await navigator.clipboard.writeText(message);
        output.hidden = true;
        status.textContent = 'Copied. Review the message before sending it.';
      } catch (_) {
        output.hidden = false; output.select();
        status.textContent = 'Copy the selected text into your message.';
      }
    };
    main.append(form);
  }
  function siteMap() {
    if (view !== 'sitemap') return;
    const heading = [...document.querySelectorAll('main h2')].find(h => h.textContent === 'Explore');
    if (!heading) return;
    const list = heading.nextElementSibling;
    const input = node('input');
    input.type = 'search';
    input.placeholder = 'Find a page';
    const result = node('span', null, 'reader-count');
    result.setAttribute('role', 'status');
    const container = node('div', null, 'reader-filters');
    container.append(field('Filter the site map', input), result);
    heading.after(container);
    list.classList.add('reader-index');
    input.oninput = () => {
      const terms = fold(input.value).split(/\s+/).filter(Boolean);
      let count = 0;
      for (const li of list.children) {
        li.hidden = !terms.every(t => fold(li.textContent).includes(t));
        if (!li.hidden) count++;
      }
      result.textContent = count + ' pages';
    };
    input.oninput();
  }
  function locators() {
    for (const svg of document.querySelectorAll('svg.home-priority-map,.place-locator svg.place-map')) {
      const initial = svg.getAttribute('viewBox').split(/\s+/).map(Number);
      let [x,y,w,h] = initial, dragging;
      const bar = node('div', null, 'locator-tools');
      bar.setAttribute('role','group');
      bar.setAttribute('aria-label','Map controls');
      function apply() {
        x = Math.max(0,Math.min(960-w,x));
        y = Math.max(0,Math.min(480-h,y));
        svg.setAttribute('viewBox',[x,y,w,h].join(' '));
        buttons.get('+').disabled = w <= 1;
        buttons.get('−').disabled = w >= 960;
      }
      const zoom = z => {
        const next = Math.min(960,Math.max(1,w*z));
        x += (w-next)/2;
        y += (h-h*next/w)/2;
        h *= next/w; w = next;
        apply();
      };
      const buttons = new Map();
      for (const [caption,label,fn] of [['+', 'Zoom in', () => zoom(.5)], ['−','Zoom out', () => zoom(2)],
        ['Fit','Fit all places', () => {[x,y,w,h]=initial; apply();}]]) {
        const b = node('button', caption);
        b.type = 'button'; b.setAttribute('aria-label',label); b.title=label; b.onclick=fn;
        buttons.set(caption,b); bar.append(b);
      }
      svg.before(bar);
      svg.setAttribute('tabindex','0');
      svg.setAttribute('aria-label',svg.getAttribute('aria-label')+' Use the arrow keys to pan, plus and minus to zoom, and zero to fit.');
      svg.addEventListener('keydown',event => {
        const key = event.key;
        if (key==='ArrowDown') y+=h/5;
        else if (key==='ArrowUp') y-=h/5;
        else if (key==='ArrowRight') x+=w/5;
        else if (key==='ArrowLeft') x-=w/5;
        else if (key==='+' || key==='=') zoom(.5);
        else if (key==='-') zoom(2);
        else if (key==='0') [x,y,w,h]=initial;
        else return;
        event.preventDefault(); apply();
      });
      svg.onpointerdown = e => {
        if (!e.isPrimary || e.button!==0) return;
        dragging = [e.clientX,e.clientY,x,y];svg.setPointerCapture(e.pointerId);
      };
      svg.onpointermove = e => {
        if (!dragging || !e.isPrimary) return;
        const bounds = svg.getBoundingClientRect();
        x = dragging[2] + (dragging[0]-e.clientX)*w/bounds.width;
        y = dragging[3] + (dragging[1]-e.clientY)*h/bounds.height;
        apply();
      };
      svg.onlostpointercapture = svg.onpointercancel = svg.onpointerup = () => {dragging=null;};
      apply();
    }
  }
  locators();
  rail();
  selectedPerson();
  corrections();
  siteMap();
})();

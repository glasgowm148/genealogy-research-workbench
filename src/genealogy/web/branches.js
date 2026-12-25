/* Tree timeline and published branch placements. No private test or sample data. */
(() => {
  'use strict';
  const {node, anchor, field, select, saveQuery, pager, fold, download} = window.GenealogyReader;
  const branches = window.GENEALOGY_BRANCHES || [];
  const branchById = new Map(branches.map(b => [b.id, b]));
  const placements = new Map();
  for (const b of branches) for (const [pid] of b.people) placements.set(pid, b);

  function chain(id) {
    const result = [], seen = new Set();
    while (branchById.has(id) && !seen.has(id)) {
      seen.add(id);
      const b = branchById.get(id);
      result.push(b);
      id = b.parent;
    }
    return result;
  }

  function downloadCSV(name, rows) {
    const cell = value => {
      const raw = String(value ?? '');
      const safe = /^\s*[=+\-@]/.test(raw) ? "'"+raw : raw;
      return '"'+safe.replaceAll('"','""')+'"';
    };
    download(name+'.csv',rows.map(row=>row.map(cell).join(',')).join('\r\n')+'\r\n','text/csv;charset=utf-8');
  }

  function branchCard(branch, common, choose) {
    const box = node('section', null, 'branch-trail');
    const title = node('h3');
    title.append(anchor(branch.url, branch.name));
    box.append(title);
    const path = node('ol');
    for (const b of chain(branch.id).reverse()) {
      const li = node('li');
      if (common?.id === b.id) li.className = 'shared-branch';
      li.append(anchor(b.url, b.name), node('span', b.date || 'Date unknown', 'meta'));
      path.append(li);
    }
    box.append(path, node('h4', 'Documentary placements'));
    if (!branch.people.length) box.append(node('p', 'No public placements on this branch.'));
    const ul = node('ul', null, 'placement-list');
    for (const [id, name, url, note] of branch.people) {
      const li = node('li');
      li.append(anchor(url, name));
      if (note) li.append(node('p', note, 'meta'));
      if (choose) {
        const b = node('button', 'Show in tree');
        b.type = 'button';
        b.onclick = () => choose(id);
        li.append(b);
      }
      ul.append(li);
    }
    box.append(ul);
    return box;
  }

  // The public model contains historical placements only. Branch paths and
  // reported dates are displayed as given, without inferring genetic dates.
  const lines = branches.flatMap(branch => branch.people.map(([id, name, url, note, external, places]) =>
    ({branch,id,name,url,note,external,places, search:fold([name,id,note,external,places,branch.name].join(' '))})));
  const linesBox = document.querySelector('[data-line-explorer]');
  if (linesBox && lines.length) {
    const controls = node('div', '', 'reader-filters');
    const query = node('input');
    query.type = 'search'; query.placeholder = 'Name, branch, place or ID';
    const group = select([['','All branches'], ...branches.map(r => [r.id,r.name])]);
    const attachment = select([['','All placements'],['noted','With a placement note'],['missing','Without a placement note']]);
    const params = new URLSearchParams(location.search);
    if (branchById.has(params.get('branch'))) group.value = params.get('branch');
    query.value = params.get('line') || '';
    if (['noted','missing'].includes(params.get('notes'))) attachment.value = params.get('notes');
    const status = node('p', '', 'reader-count');
    status.setAttribute('role','status');
    const list = node('ul', '', 'reader-list public-lines');
    const reset = node('button','Reset');
    const exportLines = node('button','Download lines CSV');
    exportLines.onclick = () => downloadCSV('documentary-lines',
      [['id','name','branch','placement','places','profile'],
       ...matches.map(r=>[r.id,r.name,r.branch.name,r.note,r.places,r.url])]);
    controls.append(field('Find a documentary line',query), field('Branch and subbranches',group),
                    field('Evidence notes',attachment), reset, exportLines);
    let matches = [];
    const pages = pager('Documentary lines',render);
    function render(n) {
      list.replaceChildren(...matches.slice(n*20,n*20+20).map(row => {
        const li = node('li'), heading = node('h3');
        heading.append(anchor(row.url,row.name),' · ', anchor(row.branch.url,row.branch.name));
        li.append(heading, node('p',row.note || 'No placement note published.'));
        if (row.places) li.append(node('p',row.places,'meta'));
        const actions = node('p',null,'reader-links');
        for (const [href,title] of [['branch-comparison.html?a=','Compare this line'],['tree.html#view=dna&person=','Family tree'],
                                     ['advanced-map.html?person=','Recorded places']]) actions.append(anchor(href+encodeURIComponent(row.id),title));
        li.append(actions);
        return li;
      }));
      pages.update(n,Math.ceil(matches.length/20));
    }
    const parents = new Map();
    function filter(save) {
      const terms = fold(query.value).split(/\s+/).filter(Boolean);
      matches = lines.filter(row => {
        if (group.value) {
          if (!parents.has(row.branch.id)) parents.set(row.branch.id,new Set(chain(row.branch.id).map(b => b.id)));
          if (!parents.get(row.branch.id).has(group.value)) return false;
        }
        return (!attachment.value || !!row.note === (attachment.value==='noted')) && terms.every(t=>row.search.includes(t));
      });
      exportLines.disabled = !matches.length;
      status.textContent = matches.length+' of '+lines.length+' documentary placements';
      render(0);
      if (save) saveQuery({line:query.value,branch:group.value,notes:attachment.value});
    }
    const written = linesBox.nextElementSibling?.nextElementSibling;
    if (written?.querySelector('table')) written.hidden = true;
    linesBox.append(controls,status,list,pages.element);
    controls.oninput = () => filter(true);
    reset.onclick = () => {query.value = group.value = attachment.value = '';filter(true);query.focus();};
    filter(false);
  }
  const history = document.querySelector('[data-branch-history]');
  if (history && branches.length) {
    const bar = node('div', '', 'reader-filters');
    const branch = select(branches.map(r => [r.id,r.name]));
    const params = new URLSearchParams(location.search);
    const key = linesBox ? 'stage' : 'branch';
    const supplied = branchById.get(params.get(key));
    const deepest = branches.reduce((a,b) => a.depth>b.depth?a:b);
    branch.value = (supplied || deepest).id;
    const deep = node('button');
    let full = params.get('ancestry') === 'all';
    bar.append(field('Trace one branch',branch), deep);
    const sequence = node('ol', '', 'branch-sequence');
    history.append(node('h2','From the root to a family line'), bar, sequence);
    function trace(save) {
      const path = chain(branch.value).reverse();
      deep.hidden = path.length <= 2;
      deep.textContent = full ? 'Show recent branches' : 'Show deep ancestry';
      deep.setAttribute('aria-expanded',String(full));
      sequence.replaceChildren(...(full ? path : path.slice(-2)).map(r => {
        const li = node('li');
        li.append(node('strong',r.date || 'Date unknown'), anchor(r.url,r.name));
        if (r.note) li.append(node('p',r.note));
        for (const [,name,url] of r.people) li.append(anchor(url,name,'placement-link'));
        return li;
      }));
      if (save) saveQuery({[key]:branch.value,ancestry:full?'all':''});
    }
    deep.onclick = () => {full=!full; trace(true);};
    branch.onchange = () => trace(true);
    trace(false);
  }

  const host = document.querySelector('[data-branch-comparison]');
  if (host && branches.length) {
    const options = [...branches.map(b => [b.id, b.name]),
      ...lines.map(line=>[line.id,line.name+' · '+line.branch.name])];
    const params = new URLSearchParams(location.search);
    const a = select(options), b = select(options);
    const terminal = branches.filter(r => r.people.length);
    const branchFor = value => branchById.get(value) || placements.get(value);
    const wanted = params.get('a');
    a.value = branchFor(wanted) ? wanted : (terminal[0] || branches[0]).id;
    b.value = branchFor(params.get('b')) ? params.get('b') :
      ([...terminal, ...branches].find(r => r !== branchFor(a.value)) || branches[0]).id;
    const bar = node('div', null, 'reader-filters');
    const swap = node('button', 'Swap branches');
    bar.append(field('First branch', a), swap, field('Second branch', b));
    const message = node('p', '', 'branch-result');
    message.setAttribute('role', 'status');
    const grid = node('div', null, 'branch-pair');
    const share = node('button', 'Copy comparison link');
    const exportPair = node('button', 'Download comparison');
    const confirmation = node('span');
    confirmation.setAttribute('role','status');
    const actions = node('div',null,'reader-links');
    actions.append(share, exportPair, confirmation);
    host.append(bar, message, actions, grid);
    const pairURL = () => {
      const url = new URL(location.href);
      url.search = new URLSearchParams({a:a.value,b:b.value});
      url.hash = document.querySelector('.line-reader') ? 'compare' : '';
      return url.href;
    };
    share.onclick = async () => {
      const link = pairURL();
      try {
        await navigator.clipboard.writeText(link);
        confirmation.textContent = 'Comparison link copied.';
      } catch (_) {
        const copy = node('input');
        copy.value = link; copy.readOnly = true;
        confirmation.replaceChildren(field('Select and copy this link', copy));
        copy.select();
      }
    };
    exportPair.onclick = () => download('comparison.json',JSON.stringify({
      first:a.value, second:b.value, firstPath:chain(branchFor(a.value).id),
      secondPath:chain(branchFor(b.value).id), url:pairURL()
    },null,2));
    function compare() {
      const left = branchFor(a.value), right = branchFor(b.value);
      const first = chain(left.id), second = new Set(chain(right.id));
      const common = first.find(row => second.has(row));
      message.replaceChildren();
      confirmation.replaceChildren();
      if (left === right) message.append('Both selections are on the same branch.');
      else if (!common) message.append('These branches have separate roots in this published model.');
      else message.append('Nearest shared branch · ', anchor(common.url, common.name),
                          common.date ? ' · ' + common.date + ' (reported)' : ' · Date unknown');
      if (placements.has(a.value) && placements.has(b.value) && a.value !== b.value) {
        const pair = new URLSearchParams({a:a.value,b:b.value});
        message.append(' ',anchor('connections.html?'+pair,'Check the recorded family connection'),' · ',
          anchor('advanced-map.html?'+new URLSearchParams({person:a.value,compare:b.value}),'Compare their places'));
      }
      grid.replaceChildren(branchCard(left, common), branchCard(right, common));
      saveQuery({a:a.value, b:b.value});
    }
    swap.onclick = () => {const previous = a.value; a.value = b.value; b.value = previous; compare();};
    a.onchange = b.onchange = compare;
    compare();
  }

  if (document.querySelector('.line-reader')) {
    window.GenealogyLines = {branches, branchById, lines, chain, placements, downloadCSV};
  }

  const views = window.GENEALOGY_TREE_VIEWS = window.GENEALOGY_TREE_VIEWS || {};
  const stationary = {zoom(){}, fit(){}, dispose(){}};
  if (branches.length) views.dna = () => (output, root, choose) => {
    const selected = placements.get(root.value);
    const intro = node('header');
    intro.append(node('h2', 'DNA branches and family lines'),
      node('p', 'Select a published branch to see its parent chain and documentary placements. A shared branch cannot identify a particular ancestor.'));
    if (root.value && !selected) intro.append(node('p', 'This person has no published branch placement.', 'note'));
    const search = node('input');
    search.type = 'search'; search.placeholder = 'Branch or person';
    const result = node('div', '', 'tree-dna-result');
    const list = node('ul', null, 'tree-dna-list');
    const wrap = node('div', null, 'branch-pair tree-dna');
    let active = selected || branches[0];
    function draw() {
      const terms = fold(search.value).trim().split(/\s+/);
      const matches = branches.filter(r => {
        const key = fold([r.name, ...r.people.map(p => [p[0],p[1],p[4],p[5]].join(' '))].join(' '));
        return terms.every(t => key.includes(t));
      });
      if (!matches.includes(active)) active = matches[0];
      list.replaceChildren();
      result.replaceChildren();
      if (!active) {
        result.append(node('p', 'No matching branches.'));
        return;
      }
      const ancestors = new Set(chain(active.id));
      for (const r of matches) {
        const li = node('li'), btn = node('button');
        btn.type = 'button';
        btn.style.setProperty('--depth', Math.min(6, r.depth));
        btn.setAttribute('aria-pressed', String(r === active));
        if (ancestors.has(r)) btn.classList.add('in-chain');
        btn.append(node('strong', r.name), node('span', r.date || 'Undated'), node('span', r.people.length));
        btn.onclick = () => {active = r; draw(); list.querySelector('[aria-pressed=true]').focus();};
        li.append(btn); list.append(li);
      }
      result.append(branchCard(active, null, choose), anchor('branch-comparison.html?a=' +
        encodeURIComponent(active.id), 'Compare this branch →'));
    }
    search.oninput = draw;
    wrap.append(list, result);
    output.append(intro, field('Search the branch model', search), wrap);
    draw();
    return stationary;
  };

  views.timeline = api => {
    const {people, pe, year, name, links} = api;
    let cache;
    return (output, root, choose) => {
      if (!cache) cache = people.map(p => {
        const events = pe(p).map(e => [year(e.date), e]).filter(([y]) => y !== null).sort((a,b) => a[0]-b[0]);
        if (!events.length) return null;
        const birth = events.find(([,e]) => e.kind === 'birth')?.[0];
        const death = events.find(([,e]) => e.kind === 'death')?.[0];
        return {p, events, start:events[0][0], end:events.at(-1)[0], birth, death, title:name(p)};
      }).filter(Boolean).sort((a,b) => a.start-b.start || a.title.localeCompare(b.title));
      const title = node('h2', 'The family timeline');
      const note = node('p', 'Each line spans the first and last dated events. A solid line marks a recorded birth to death. Select a name for the dossier.');
      output.append(title, note);
      if (!cache.length) {output.append(node('p', 'No dated events available.')); return stationary;}
      const allYears = cache.map(r => r.end);
      const lo = cache[0].start, hi = allYears.reduce((m,y) => Math.max(m,y), lo + 1);
      const section = node('div', null, 'life-timeline'), rail = node('div', null, 'time-labels');
      const labels = node('div');
      for (let i = 0; i < 5; i++) labels.append(node('span', Math.round(lo + (hi-lo)*i/4)));
      rail.append(node('strong', 'Recorded years'), labels);
      let page = Math.max(0, Math.floor(cache.findIndex(r => r.p.id === root.value)/40));
      const nav = pager('People on the timeline', next => {page = next; draw();});
      const scale = year => 100 * (year - lo) / (hi-lo) + '%';
      const search = node('input');
      search.type = 'search';
      const rows = node('ul');
      let found = cache;
      function draw() {
        rows.replaceChildren();
        const pages = Math.ceil(found.length / 40);
        nav.update(page, pages);
        for (const row of found.slice(page*40, page*40+40)) {
          const li = node('li');
          if (row.p.id === root.value) li.className = 'is-current';
          const select = node('button', row.title);
          select.type = 'button'; select.onclick = () => choose(row.p.id);
          const plot = node('div', null, 'time-plot');
          const line = node('span', null, 'time-span');
          line.style.left = scale(row.start); line.style.right = 100 - parseFloat(scale(row.end)) + '%';
          if (row.birth != null && row.death != null && row.death >= row.birth) {
            const life = node('span', null, 'time-life');
            life.style.left = scale(row.birth); life.style.right = 100 - parseFloat(scale(row.death)) + '%';
            plot.append(life);
          }
          plot.append(line);
          for (const [y,e] of row.events) {
            const dot = node('span', null, 'time-dot');
            dot.style.left = scale(y); dot.title = e.kind + ' · ' + e.date; plot.append(dot);
          }
          const years = anchor(links[row.p.id] + '#events', row.start === row.end ? String(row.start) : `${row.start}–${row.end}`);
          const label = node('div');
          label.append(select, years);
          li.append(label, plot); rows.append(li);
        }
        if (!found.length) rows.append(node('li', 'No matching people.'));
      }
      search.oninput = () => {found = cache.filter(r => fold(r.title).includes(fold(search.value.trim()))); page = 0; draw();};
      section.append(rail, rows, nav.element);
      output.append(field('Find on the timeline', search), section);
      draw();
      return stationary;
    };
  };
})();

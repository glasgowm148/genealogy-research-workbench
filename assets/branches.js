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
  const host = document.querySelector('[data-branch-comparison]');
  const inlinePair = Boolean(host?.closest('#compare') && lines.length > 1);
  let comparePeople, clearPending;
  const address=new URLSearchParams(location.search);
  const scoped=['person','familyGroup','placeGroup','studyGroup'].some(key=>address.get(key));
  if (!linesBox && scoped && document.querySelector('.line-reader')) window.GenealogyReader.readSelection();
  if (linesBox && lines.length) {
    let selection;
    const controls = node('div', '', 'reader-filters');
    const query = node('input');
    query.type = 'search'; query.placeholder = 'Name, branch, place or ID';
    const group = select([['','All branches'], ...branches.map(r => [r.id,r.name])]);
    const attachment = select([['','All placements'],['noted','With a placement note'],['missing','Without a placement note']]);
    const identifiers = select([['','All people'],['linked','With a public identifier'],['unlinked','Without a public identifier']]);
    const params = new URLSearchParams(location.search);
    if (['linked','unlinked'].includes(params.get('identifier'))) identifiers.value=params.get('identifier');
    if (branchById.has(params.get('branch'))) group.value = params.get('branch');
    query.value = params.get('line') || '';
    if (['noted','missing'].includes(params.get('notes'))) attachment.value = params.get('notes');
    const status = node('p', '', 'reader-count');
    status.setAttribute('role','status');
    const list = node('ul', '', 'reader-list public-lines');
    const reset = node('button','Reset');
    const exportLines = node('button','Download lines CSV');
    exportLines.onclick = () => downloadCSV('documentary-lines',
      [['id','name','branch','placement','places','profile','public_identifiers'],
       ...matches.map(r=>[r.id,r.name,r.branch.name,r.note,r.places,r.url,r.external])]);
    controls.append(field('Find a documentary line',query), field('Branch and subbranches',group),
                    field('Evidence notes',attachment), field('Public identifiers',identifiers), reset, exportLines);
    let matches = [];
    const pages = pager('Documentary lines',render);
    // Keep the first person selected as the reader filters or pages through other lines.
    let pending;
    const prompt = node('p', '', 'line-prompt');
    prompt.setAttribute('role','status');
    function mark(row) {
      pending = row;
      prompt.replaceChildren();
      if (row) {
        const cancel = node('button','Cancel comparison');
        cancel.type = 'button';
        cancel.onclick = () => {mark(null); query.focus();};
        prompt.append(row.name+' selected. Choose a second line. ',cancel);
      }
      for (const button of list.querySelectorAll('[data-compare-line]')) {
        button.setAttribute('aria-pressed',String(button.dataset.compareLine===pending?.id));
      }
    }
    clearPending = () => {if (pending) mark(null);};
    function chooseLine(row) {
      if (pending && pending.id !== row.id) comparePeople(pending.id,row.id);
      else mark(pending ? null : row);
    }
    function render(n) {
      list.replaceChildren(...matches.slice(n*20,n*20+20).map(row => {
        const li = node('li'), heading = node('h3');
        heading.append(anchor(row.url,row.name),window.GenealogyReader.peek('person',row.id,row.name),' · ', anchor(row.branch.url,row.branch.name));
        li.append(heading, node('p',row.note || 'No placement note published.'));
        if (row.external) li.append(node('p',row.external,'meta'));
        if (row.places) li.append(node('p',row.places,'meta'));
        const actions = node('p',null,'reader-links');
        if (inlinePair) {
          const button = node('button','Compare this line');
          button.type = 'button';
          button.dataset.compareLine = row.id;
          button.setAttribute('aria-pressed',String(pending?.id===row.id));
          button.onclick = () => chooseLine(row);
          actions.append(button);
        } else actions.append(anchor('branch-comparison.html?a='+encodeURIComponent(row.id),'Compare this line'));
        actions.append(anchor('tree.html#view=dna&person='+encodeURIComponent(row.id),'Family tree'),
                       anchor('advanced-map.html?person='+encodeURIComponent(row.id),'Recorded places'));
        li.append(actions);
        return li;
      }));
      pages.update(n,Math.ceil(matches.length/20));
    }
    const parents = new Map();
    function filter(save) {
      const terms = fold(query.value).split(/\s+/).filter(Boolean);
      matches = lines.filter(row => {
        if (selection && !selection.matches([row.id])) return false;
        if (identifiers.value && Boolean(row.external)!==(identifiers.value==='linked')) return false;
        if (group.value) {
          if (!parents.has(row.branch.id)) parents.set(row.branch.id,new Set(chain(row.branch.id).map(b => b.id)));
          if (!parents.get(row.branch.id).has(group.value)) return false;
        }
        return (!attachment.value || !!row.note === (attachment.value==='noted')) && terms.every(t=>row.search.includes(t));
      });
      exportLines.disabled = !matches.length;
      status.textContent = matches.length+' of '+lines.length+' documentary placements';
      if (selection?.members && !lines.some(r=>selection.members.has(r.id))) {
        status.textContent = 'No direct placement has been published for this selection. Sharing a family or place alone does not establish a DNA connection.';
      }
      render(0);
      if (save) saveQuery({line:query.value,branch:group.value,notes:attachment.value,identifier:identifiers.value});
    }
    const written = linesBox.nextElementSibling?.nextElementSibling;
    if (written?.querySelector('table')) written.hidden = true;
    linesBox.append(controls,status);
    if (inlinePair) linesBox.append(prompt);
    linesBox.append(list,pages.element);
    controls.oninput = () => filter(true);
    reset.onclick = () => {clearPending();selection?.clear();query.value = group.value = attachment.value = identifiers.value = '';filter(true);query.focus();};
    if (scoped) {
      status.textContent='Finding linked lines…';
      controls.inert=true;
      window.GenealogyReader.readSelection().then(value=>{
        selection=value;
        if (selection) selection.onchange = () => filter(false);
        controls.inert=false;
        filter(false);
      });
    } else filter(false);
  }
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
    function compare(save = true) {
      clearPending?.();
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
      if (save) saveQuery({a:a.value, b:b.value});
    }
    comparePeople = (left,right) => {
      a.value = left;
      b.value = right;
      compare();
      if (location.hash !== '#compare') location.hash = 'compare';
      else {
        // The reader can scroll back to the placements without changing the fragment.
        const chapter = host.closest('#compare'), fold = host.closest('details');
        if (fold) fold.open = true;
        chapter.tabIndex = -1;
        chapter.focus({preventScroll:true});
        chapter.scrollIntoView({block:'start'});
      }
    };
    swap.onclick = () => {const previous = a.value; a.value = b.value; b.value = previous; compare();};
    a.onchange = b.onchange = () => compare();
    // Showing the initial pair must not rewrite an unrelated chapter bookmark.
    compare(false);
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

  // The same connected groups and partners as the whole-tree drawing. The
  // last group can contain people without links. They are not one family.
  function timelineIndex({atlas, people, pe, vitalRecord, year, name, placeBy, regionOfPlace}) {
    const groupFor = new Map();
    for (const [title, roots, size, anchor] of atlas?.groups || []) {
      const group = {title, size, anchor, first: Infinity};
      const ids = new Set(roots);
      for (const id of ids) {
        groupFor.set(id, group);
        for (const child of atlas.kids?.[id] || []) ids.add(child);
        for (const partner of atlas.beside?.[id] || []) ids.add(partner);
      }
    }
    const unplaced = {title:'Other people', first:Infinity};
    const rows = people.map(p => {
      const all = pe(p);
      const events = all.map(e => [year(e.date), e]).filter(([y]) => y !== null).sort((a,b) => a[0]-b[0]);
      const born = vitalRecord(p, 'birth', all);
      const birth = year(born?.date) ?? undefined;
      const death = year(vitalRecord(p, 'death', all)?.date) ?? undefined;
      const group = groupFor.get(p.id) || unplaced;
      const start = events[0]?.[0], end = events.at(-1)?.[0];
      if (start != null) group.first = Math.min(group.first, start);
      const places = all.map(e => placeBy.get(e.place_id)).filter(Boolean);
      const place = placeBy.get(born?.place_id) ||
        events.map(([,e]) => placeBy.get(e.place_id)).find(Boolean) || places[0];
      const region = (place && regionOfPlace(place)) || 'Location unknown';
      const words = fold([p.id, p.external_id, ...(p.names || []).map(n=>n.value), group.title, region,
        ...all.map(e=>e.date), ...places.map(p=>p.name)].join(' '));
      return {p, events, group, start, end, birth, death, title:name(p), region, words};
    });
    const colours = ['#3f6ea8','#b5762a','#2f7d62','#8a4f9e','#c0504d','#3c97ad','#8c7d22','#c4688f'];
    const regions = new Map();
    let lo = Infinity, hi = -Infinity;
    for (const r of rows) {
      regions.set(r.region,(regions.get(r.region)||0)+1);
      if (r.start != null) {lo = Math.min(lo,r.start); hi = Math.max(hi,r.end);}
    }
    const palette = new Map([...regions].sort((a,b) => b[1]-a[1] || a[0].localeCompare(b[0]))
      .map(([label],i) => [label, colours[i] || '#737b74']));
    return {rows, palette, lo, hi:Math.max(hi,lo+1)};
  }

  views.timeline = api => {
    const {links, portable} = api;
    let cache;
    return (output, root, choose) => {
      const {rows:people, palette, lo, hi} = cache ??= timelineIndex(api);
      const title = node('h2', 'The family timeline');
      const note = node('p', 'Each band follows one family. Dots mark events, colour shows the birth or first known region, and a solid line runs from recorded birth to death. Select a name for the dossier.');
      output.append(title, note);
      if (!people.length) {output.append(node('p', 'No public people available.')); return stationary;}
      const hash = new URLSearchParams(location.hash.slice(1));
      const params = new URLSearchParams(location.search);
      const read = key => hash.get(key) || params.get(key) || '';
      const filters = node('div', null, 'reader-filters timeline-controls');
      const search = node('input');
      search.type = 'search'; search.value = read('laneSearch'); search.placeholder = 'Name, place, year or ID';
      const order = select([['oldest','Earliest roots'],['size','Largest families'],['people','Individual dates']]);
      if (['oldest','size','people'].includes(read('laneSort'))) order.value = read('laneSort');
      const regions = select([['','All regions'], ...[...palette.keys()].map(region => [region,region])]);
      if (palette.has(read('laneRegion'))) regions.value = read('laneRegion');
      const reset = node('button','Clear filters'), save = node('button','Export timeline');
      reset.type = save.type = 'button';
      filters.append(field('Find on the timeline',search),field('Order',order),field('Birth or first known region',regions),save,reset);
      const count = node('p',null,'meta'); count.setAttribute('role','status');
      const section = node('div', null, 'life-timeline'), rail = node('div', null, 'time-labels');
      const labels = node('div');
      if (Number.isFinite(lo)) {
        const ticks = Math.min(4,hi-lo);
        for (let i=0; i<=ticks; i++) labels.append(node('span',Math.round(lo+(hi-lo)*i/ticks)));
        rail.append(node('strong','Recorded years'), labels);
      } else rail.hidden = true;
      let found = [], page = 0;
      const nav = pager('People on the timeline', next => {page = next; draw();});
      const scale = yr => 100 * (yr-lo) / (hi-lo) + '%';
      const rows = node('ul');
      function draw() {
        rows.replaceChildren();
        nav.update(page,Math.ceil(found.length/40));
        let previous;
        for (const row of found.slice(page*40,page*40+40)) {
          if (order.value !== 'people' && row.group !== previous) {
            const group = node('li',null,'time-group');
            group.append(node('h3',row.group.title));
            if (row.group.anchor) {
              const label = row.group.size.toLocaleString() + ' people';
              group.append(node('span',Number.isFinite(row.group.first) ? label+' · From '+row.group.first : label));
            }
            rows.append(group); previous = row.group;
          }
          const li = node('li');
          if (row.p.id === root.value) li.className = 'is-current';
          const open = node('button',row.title);
          open.type = 'button'; open.onclick = () => choose(row.p.id);
          const label = node('div'), plot = node('div', null, 'time-plot');
          li.style.setProperty('--lane-colour',palette.get(row.region));
          const years = row.start == null ? 'Undated' : row.start === row.end ? String(row.start) : `${row.start}–${row.end}`;
          const dates = anchor(links[row.p.id]+(portable?'':'#events'),years);
          label.append(open,dates,node('span',row.region,'time-region'));
          li.append(label,plot); rows.append(li);
          if (row.start == null) {plot.classList.add('undated'); continue;}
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
        }
        if (!found.length) rows.append(node('li','No matching people.'));
      }
      function address() {
        const active = new URLSearchParams();
        if (order.value !== 'oldest') active.set('laneSort',order.value);
        if (regions.value) active.set('laneRegion',regions.value);
        if (search.value) active.set('laneSearch',search.value);
        return active;
      }
      const earliest = (a,b) => (a.start ?? Infinity) - (b.start ?? Infinity) || a.title.localeCompare(b.title);
      function update(saveAddress = true) {
        const words = fold(search.value).trim().split(/\s+/).filter(Boolean);
        found = people.filter(row => (!regions.value || row.region === regions.value) && words.every(w=>row.words.includes(w)));
        found.sort((a,b) => {
          if (a.group === b.group || order.value === 'people') return earliest(a,b);
          const x = a.group, y = b.group;
          return Number(!x.anchor)-Number(!y.anchor) || (order.value==='size' && y.size-x.size) ||
            x.first-y.first || x.title.localeCompare(y.title) || String(x.anchor).localeCompare(String(y.anchor));
        });
        page = saveAddress ? 0 : Math.max(0,Math.floor(found.findIndex(r=>r.p.id===root.value)/40));
        save.disabled = !found.length;
        count.textContent = found.length.toLocaleString()+' of '+people.length.toLocaleString()+' people';
        if (saveAddress) {
          const url = new URL(location.href);
          for (const key of ['laneSort','laneRegion','laneSearch']) url.searchParams.delete(key);
          const state = address();
          state.set('view','timeline');
          if (root.value) state.set('person',root.value);
          url.hash = state;
          history.replaceState(history.state,'',url);
        }
        draw();
      }
      search.oninput = order.onchange = regions.onchange = () => update();
      reset.onclick = () => {order.value='oldest';regions.value=search.value='';update();search.focus();};
      save.onclick = () => downloadCSV('family-timeline',[
        ['Family','ID','Person','Region','First event','Last event','Birth','Death','Profile'],
        ...found.map(r=>[r.group.title,r.p.id,r.title,r.region,r.start,r.end,r.birth,r.death,links[r.p.id]])
      ]);
      section.append(rail, rows, nav.element);
      output.append(filters,count,section);
      update(false);
      return {...stationary,address};
    };
  };
})();

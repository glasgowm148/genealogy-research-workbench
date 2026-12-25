/* The places map supplies the projection, pan, zoom, keyboard controls and clustering. */
window.GenealogyGeography = api => {
  'use strict';
  const {geography, host, draw, people, personBy, places, placeBy, events, relationships, links,
    name, year, regionOfPlace, assess, PARENT_KINDS, relativeIndex, givenPart, surnamePart} = api;
  const {node, anchor, fold, field, select, saveQuery, pager, download} = window.GenealogyReader;
  const advanced = geography.dataset.geography === 'advanced-map';
  const site = window.GENEALOGY_SITE_DATA.site;
  const urls = {...site.place_urls, ...site.place_routes};
  const area = place => place ? regionOfPlace(place, 'Places without a broader jurisdiction') : '';
  const located = p => p && Number.isFinite(p.latitude) && Number.isFinite(p.longitude);
  const owners = new Map(events.map(e => [e.id,new Set(e.participant_ids || [])]));
  for (const p of people) for (const eid of p.event_ids || []) owners.get(eid)?.add(p.id);
  const records = events.map(e => ({
    place:placeBy.get(e.place_id), y:year(e.date), date:e.date || 'Undated', type:e.kind.replaceAll('_', ' '),
    title:e.description || '', ids:[...owners.get(e.id)], source:'event'
  }));
  for (const row of window.GENEALOGY_RECORD_PLACES || []) {
    records.push({place:placeBy.get(row.p), y:row.y, date:row.y || 'Undated', type:row.k,
                  title:row.t, url:row.u, ids:row.ids, source:'record'});
  }
  for (const r of records) {
    r.region = area(r.place);
    r.search = fold([r.place?.name,r.region,r.date,r.type,r.title,...r.ids.map(pid => {
      const p = personBy.get(pid);
      return [name(p),pid,p?.external_id].join(' ');
    })].join(' '));
  }
  const chronological = (a,b) => (a.y ?? Infinity) - (b.y ?? Infinity);
  records.sort(chronological);
  const params = new URLSearchParams(location.search);
  const tools = node('form', '', 'reader-filters geography-filters');
  tools.setAttribute('aria-label', 'Filter map and table');
  const fields = new Map();
  function control(key, label, input, container = tools) {
    input.name = key;
    if (input.tagName === 'SELECT') input.value = params.has(key) &&
      [...input.options].some(o => o.value === params.get(key)) ? params.get(key) : input.options[0].value;
    else input.value = params.get(key) || '';
    fields.set(key, input);
    container.append(field(label, input));
    return input;
  }
  function menu(values, all = 'All') {
    return select([['',all], ...[...new Set(values.filter(Boolean))].sort((a,b) => a.localeCompare(b)).map(v => [v,v])]);
  }
  const q = control('q', 'Search', node('input')); q.type = 'search'; q.placeholder = 'Person, place or reference';
  const region = control('region', 'Country or region', menu(places.map(area)));
  const mode = control('source', 'Show', select([['','Events and sources'],['event','Life events'],['record','Source associations']]));
  const kind = control('kind', 'Record type', menu(records.map(r => r.type)));
  const from = control('from', 'From year', node('input')), to = control('to', 'To year', node('input'));
  for (const input of [from,to]) {input.type = 'number'; input.min='1'; input.max='9999';}
  const refinements = node('details', null, 'geo-refine');
  const more = node('div', null, 'reader-filters');
  const summaryFilters = node('summary', 'People, relatives and locations');
  refinements.append(summaryFilters, more);
  const time = control('dateMode', 'Dates', select([
    ['', 'Use year range'], ['dated', 'Dated only'], ['include', 'Include undated'], ['only', 'Undated only']
  ]), more);
  const locationState = control('location', 'Location', select([
    ['', 'All locations'], ['located', 'With coordinates'], ['unmapped', 'Without coordinates'],
    ['unknown', 'Place missing'], ['unresolved', 'Named place without coordinates']
  ]), more);
  const precision = control('precision','Location precision',menu(places.map(p=>p.precision)),more);
  const nameInputs = new Map();
  let sex, study, familyIndex;
  if (advanced) {
    const sexLabels = {M:'Male', F:'Female', U:'Unknown', X:'Other', '?':'Unrecorded'};
    const sexes = [...new Set(people.map(p=>p.sex || '?'))].sort();
    sex = control('sex', 'Sex as recorded', select([['','All'],...sexes.map(id=>[id,sexLabels[id]||id])]),more);
    const studies = new Set(people.flatMap(p=>p.study_ids||[]));
    const choices = (window.GENEALOGY_SITE_DATA.studies||[]).filter(s=>studies.has(s.id))
      .sort((a,b)=>a.title.localeCompare(b.title)).map(s=>[s.id,s.title]);
    if (choices.length) study = control('study','Study or group',select([['','All'],...choices]),more);
    for (const [key, label] of [['first','Given name'],['last','Surname'],['spouse','Partner’s name'],
        ['father','Father’s name'],['mother','Mother’s name'],['child','Child’s name'],['sibling','Sibling’s name']]) {
      const input = control(key, label, node('input'), more);
      input.type = 'search';
      nameInputs.set(key,input);
    }
    refinements.append(node('p','All person filters must match the same participant. Each relative is matched separately. Disproved links are excluded.','meta'));
  }
  const extraInputs = [...more.querySelectorAll('input,select')];
  refinements.open = extraInputs.some(f=>f.value);
  function peopleMatching(a,b,branch) {
    const active = new Map([...nameInputs].filter(([,el])=>el.value.trim())
      .map(([k,el])=>[k,fold(el.value.trim()).split(/\s+/)]));
    if (!active.size && !sex?.value && !study?.value && !a.size && !b.size && !branch) return null;
    const relatives = [...active.keys()].filter(k=>k!=='first' && k!=='last');
    const hasWords = (words, text) => words.every(w=>text.includes(w));
    if (relatives.length && !familyIndex) familyIndex=relativeIndex();
    const kept = new Set();
    for (const p of people) {
      if ((a.size || b.size) && !a.has(p.id) && !b.has(p.id)) continue;
      if (branch && !branch.has(p.id)) continue;
      if (sex?.value && (p.sex||'?')!==sex.value) continue;
      if (study?.value && !p.study_ids?.includes(study.value)) continue;
      if (active.has('first') && !hasWords(active.get('first'),givenPart(p.names||[]))) continue;
      if (active.has('last') && !hasWords(active.get('last'),surnamePart(p.names||[]))) continue;
      if (relatives.length) {
        const rel=familyIndex.relatives(p.id, active.has('sibling'));
        if (!relatives.every(role=>rel[role].some(id=>
          (personBy.get(id)?.names||[]).some(n=>hasWords(active.get(role),fold(n.value)))))) continue;
      }
      kept.add(p.id);
    }
    return kept;
  }
  const clear = node('button', 'Clear filters'); clear.type = 'reset'; tools.append(clear);
  tools.onsubmit = e => e.preventDefault();
  const options = node('div', '', 'reader-filters geo-options');
  const years = records.map(r => r.y).filter(Number.isFinite);
  const sliders = [];
  if (years.length) {
    const min = years.reduce((a,b) => Math.min(a,b)), max = years.reduce((a,b) => Math.max(a,b));
    if (advanced && min < max) {
      for (const [input,label,initial] of [[from,'Start of period',min],[to,'End of period',max]]) {
        const range = node('input');
        range.type = 'range'; range.min = min; range.max = max;
        range.oninput = () => {input.value = range.value; filter();};
        sliders.push(() => {range.value = input.value || initial;});
        options.append(field(label,range));
      }
    }
    for (const [text,lo,hi] of [['Before 1700',null,1699],['1700–1799',1700,1799],['1800–1899',1800,1899],
                             ['1900 onwards',1900,null],['Full range',null,null]]) {
      if (lo > max || (hi != null && hi < min)) continue;
      const b = node('button', text); b.type = 'button';
      b.onclick = () => {from.value = lo || ''; to.value = hi || ''; filter();};
      options.append(b);
    }
  }
  const peopleByName = [...people].sort((a,b)=>name(a).localeCompare(name(b)));
  const children = new Map();
  for (const r of relationships) {
    if (!PARENT_KINDS.includes(r.kind.toLowerCase()) || assess(r).level === 'disproved') continue;
    if (!children.has(r.object_id)) children.set(r.object_id, new Set());
    children.get(r.object_id).add(r.subject_id);
  }
  const origins = node('div','','reader-filters journey-controls');
  const parents = [...children].flatMap(([p,kids]) => [...kids].map(k => [k,p]));
  const hasParent = new Set(parents.map(([c])=>c));
  const descendantCount = window.GenealogyGraph.descendants(parents);
  const roots = advanced && control('roots','People to choose from',select([
    ['','All people'],['heads','Family heads'],['parents','People with children']
  ]),origins);
  const minimum = advanced && control('descendants','Minimum descendants',node('input'),origins);
  if (minimum) {minimum.type='number';minimum.min='0';minimum.max=String(people.length);}
  function personMenu(key, label) {
    const line = node('div',null,'geo-picker');
    const search = node('input');
    search.type = 'search';
    search.placeholder = 'Find a name or ID';
    line.append(field('Find ' + label.toLowerCase(), search));
    const picker = control(key, label, select([['','All people']]), line);
    const refresh = id => {
      const terms = fold(search.value).trim().split(/\s+/);
      const candidates = peopleByName.filter(p => {
        if (roots.value && (!children.has(p.id) || (roots.value==='heads' && hasParent.has(p.id)))) return false;
        if (minimum.value && descendantCount(p.id)<Number(minimum.value)) return false;
        return terms.every(t => fold([name(p),p.id,p.external_id].join(' ')).includes(t));
      });
      const shortlist = candidates.slice(0,100);
      if (personBy.has(id) && !shortlist.some(p => p.id === id)) shortlist.unshift(personBy.get(id));
      picker.replaceChildren(new Option(search.value || roots.value || minimum.value ? `${candidates.length} matches · choose one` : 'All people',''));
      for (const p of shortlist) {
        const count = roots.value || minimum.value ? ' · ' + descendantCount(p.id) + ' descendants' : '';
        picker.add(new Option(name(p) + ' · ' + (p.external_id || p.id) + count, p.id));
      }
      picker.value = personBy.has(id) ? id : '';
    };
    refresh(params.get(key));
    search.oninput = () => {refresh(''); filter();};
    origins.append(line);
    return {picker, refresh, reset() {search.value=''; refresh('');}};
  }
  const first = advanced && personMenu('person','First person');
  const other = advanced && personMenu('compare','Second person');
  if (advanced) {
    for (const input of [roots,minimum]) input.addEventListener(input===roots?'change':'input',()=>{
      first.refresh(''); other.refresh('');
    });
  }
  const generations = advanced && control('depth', 'Include descendants', select([
    ['','Person only'],['1','Children'],['2','Two generations'],['3','Three generations'],['4','Four generations'],['5','Five generations'],['all','All generations']
  ]), origins);
  const branches = window.GENEALOGY_BRANCHES || [];
  const dna = advanced && branches.length && control('branch','DNA placement',
    select([['','All branches'], ...branches.map(r => [r.id,r.name])]), origins);
  const lines = advanced && control('lines','Connections',select([['','Connect dated places'],['family','Parent and child locations'],['off','Hide lines']]),origins);
  function family(id) {
    const seen = new Set();
    if (!id) return seen;
    const todo = [[id, 0]];
    const depth = generations.value === 'all' ? Infinity : Number(generations.value);
    seen.add(id);
    for (let i = 0; i < todo.length; i++) {
      const [pid, n] = todo[i];
      if (n >= depth) continue;
      for (const child of children.get(pid) || []) {
        if (!seen.has(child)) {seen.add(child); todo.push([child, n+1]);}
      }
    }
    return seen;
  }
  const summary = node('p', '', 'reader-count'); summary.setAttribute('role','status');
  const results = node('section',null,'journey-table');
  const views = node('div',null,'reader-filters geo-display');
  const display = control('view', 'View', select([['','Map and table'],['table','Table only'],['map','Map only']]), views);
  const grouping = control('group', 'Rows', select([['','Records'],['place','Locations'],['person','Individuals'],['region','Regions']]), views);
  const exportButton = node('button','Export visible data'); exportButton.type='button'; views.append(exportButton);
  const csvButton = node('button','Download table CSV'); csvButton.type='button'; views.append(csvButton);
  const detail = node('section', null, 'place-inspector'); detail.hidden=true;
  const table = node('table'), caption = node('caption','Matching records');
  const head = table.createTHead(), body = table.createTBody();
  table.prepend(caption);
  const wrap = node('div',null,'table-wrap'); wrap.append(table);
  const nav = pager('Map results', next => {page = next; tableRows(); caption.focus();});
  caption.tabIndex = -1;
  results.append(wrap,nav.element);
  host.before(tools);
  if (advanced) {
    host.before(origins,node('p','The first line is green and the second is purple. Descendant groups include uncertain parent links. Each journey connects one person’s dated events.','hint'));
  }
  host.before(options,refinements,views,summary);
  host.after(detail,results);
  if (!draw) {host.append(node('p','No public coordinates supplied. The table includes unlocated records.','empty-state')); display.disabled=true;}
  let page = 0, found = [], byPlace, tableData = [];
  function personLink(id) {return anchor(links[id], name(personBy.get(id)));}
  function placeLink(p) {return p ? anchor(urls[p.id],p.name) : 'No place supplied';}
  function names(ids) {
    const span = node('span');
    ids.forEach((id,i) => {if (i) span.append(', '); span.append(personLink(id));});
    return ids.length ? span : '—';
  }
  function buildTable() {
    const by = grouping.value;
    const headings = by ? [by === 'region' ? 'Region' : by === 'place' ? 'Location' : 'Person',
                           'Events','Citations','First year','Last year'] : ['Date','Record','Place','People','Precision'];
    head.replaceChildren();
    const tr = head.insertRow();
    headings.forEach(h => {const th=node('th',h);th.scope='col';tr.append(th);});
    if (!by) tableData = found;
    else {
      const groups = new Map();
      for (const row of found) {
        const keys = by === 'region' ? [row.region] : by === 'place' ? [row.place?.id] : row.matched;
        for (const key of keys) {
          if (!groups.has(key)) groups.set(key,{key,events:0,cited:0});
          const x = groups.get(key);
          if (row.source === 'record') x.cited++; else x.events++;
          if (row.y) {x.first ??= row.y; x.last = row.y;}
        }
      }
      tableData = [...groups.values()].sort((a,b) => b.events + b.cited - a.events - a.cited);
    }
    page = 0; tableRows();
  }
  function tableRows() {
    const by = grouping.value, size = 50;
    caption.textContent = `${tableData.length.toLocaleString()} ${by ? 'groups' : 'records'}`;
    body.replaceChildren();
    for (const row of tableData.slice(page*size,page*size+size)) {
      const tr = body.insertRow();
      const cells = by ? [
        by === 'region' ? row.key || 'Unknown' : by === 'person' ? personLink(row.key) : placeLink(placeBy.get(row.key)),
        row.events, row.cited, row.first || '—', row.last || '—'
      ] : [row.date, row.url ? anchor(row.url,row.title) : row.type, placeLink(row.place), names(row.matched), row.place?.precision || 'Unstated'];
      for (const cell of cells) tr.insertCell().append(cell);
      if (row.group) tr.dataset.line = row.group;
    }
    nav.update(page, Math.ceil(tableData.length / size));
  }
  host.addEventListener('placepicked', e => {
    const p = e.detail, rows = byPlace.get(p.id) || [];
    const title = node('h2'); title.append(placeLink(p));
    const ul = node('ul');
    for (const row of rows.slice(0,20)) {
      const li = node('li', row.date + ' · ');
      li.append(row.url ? anchor(row.url,row.title) : row.type, ' · ', names(row.matched));
      ul.append(li);
    }
    const close = node('button','Close place'); close.onclick = () => {detail.hidden=true; host.querySelector('svg')?.focus();};
    detail.replaceChildren(title,node('p',`${rows.length} records · ${p.precision || 'Precision unspecified'} · ${p.latitude}, ${p.longitude}`),
                           ul,close);
    if (rows.length > 20) detail.insertBefore(node('p','First 20 results. Open the place for more.'),close);
    detail.hidden=false;
    host.querySelector('.map-caption').textContent=`${p.name} · ${rows.length} matching records. Details below the map.`;
  });
  function filter(save = true) {
    const terms=fold(q.value.trim()).split(/\s+/);
    const a = advanced ? family(first.picker.value) : new Set();
    const b = advanced ? family(other.picker.value) : new Set();
    const branch = dna && dna.value && new Set(branches.find(r=>r.id===dna.value).people.map(p=>p[0]));
    const selected = peopleMatching(a,b,branch);
    const activeCount = extraInputs.filter(f=>f.value).length;
    summaryFilters.textContent = (advanced ? 'People, relatives and locations' : 'Dates and locations') +
      (activeCount ? ' · ' + activeCount + ' active' : '');
    const onlyUndated = time.value==='only';
    from.disabled = to.disabled = onlyUndated;
    options.querySelectorAll('input,button').forEach(el=>el.disabled=onlyUndated);
    sliders.forEach(sync => sync());
    const journeys = new Map(), persons = new Set(), earliestPlace = new Map(), sourceUrls = new Set();
    byPlace = new Map();
    let citations=0, mapped=0;
    found = records.filter(r => {
      if ((mode.value && mode.value !== r.source) || (kind.value && r.type !== kind.value) ||
          (region.value && r.region !== region.value) || (precision.value && r.place?.precision!==precision.value) ||
          !terms.every(t=>r.search.includes(t))) return false;
      if (r.y == null) {
        if (time.value==='dated' || (!time.value && (from.value || to.value))) return false;
      } else if (onlyUndated || (from.value && r.y < +from.value) || (to.value && r.y > +to.value)) return false;
      if ((locationState.value==='located' && !located(r.place)) ||
          (locationState.value==='unmapped' && located(r.place)) ||
          (locationState.value==='unknown' && r.place) ||
          (locationState.value==='unresolved' && (!r.place || located(r.place)))) return false;
      r.matched = selected ? r.ids.filter(id=>selected.has(id)) : r.ids;
      if (selected && !r.matched.length) return false;
      const firstMatch=r.matched.some(id=>a.has(id)), secondMatch=r.matched.some(id=>b.has(id));
      r.group = firstMatch && secondMatch ? 'both' : firstMatch ? 'first' : secondMatch ? 'other' : '';
      if (r.source === 'record') {citations++;sourceUrls.add(r.url);}
      r.matched.forEach(id=>persons.add(id));
      if (located(r.place)) {
        mapped++;
        if (!byPlace.has(r.place.id)) byPlace.set(r.place.id,[]);
        byPlace.get(r.place.id).push(r);
        if (advanced && lines.value==='family' && r.source==='event' && r.y) {
          for (const pid of r.matched) {
            if ((a.size || b.size) && !a.has(pid) && !b.has(pid)) continue;
            if (!earliestPlace.has(pid)) earliestPlace.set(pid,r.place);
          }
        }
        if (advanced && !lines.value && r.source === 'event' && r.y) {
          for (const pid of r.matched) {
            if (!a.has(pid) && !b.has(pid)) continue;
            if (!journeys.has(pid)) journeys.set(pid, []);
            const path = journeys.get(pid);
            if (path.at(-1)?.id !== r.place.id) path.push(r.place);
          }
        }
      }
      return true;
    });
    const paths = [...journeys].filter(([,p])=>p.length>1).map(([id,p])=>[a.has(id)?'#20684d':'#824783',p]);
    if (advanced && lines.value==='family') {
      const connections = new Set();
      for (const [c,p] of parents) {
        const start=earliestPlace.get(p), end=earliestPlace.get(c);
        if (!start || !end || start===end) continue;
        const key=JSON.stringify([start.id,end.id].sort());
        if (connections.has(key)) continue;
        connections.add(key);
        paths.push([b.has(c)?'#824783':'#20684d',[start,end]]);
      }
    }
    summary.textContent = `${found.length-citations} events · ${sourceUrls.size} citations · ${persons.size} people · ${byPlace.size} mapped places · ${found.length-mapped} without coordinates`;
    if (advanced && lines.value==='family') summary.textContent += ' · Lines join the earliest dated places shown for each parent and child.';
    if (!onlyUndated && from.value && to.value && +from.value > +to.value) summary.textContent = 'The start year is later than the end year.';
    detail.hidden = true;
    host.hidden = display.value==='table' && Boolean(draw);
    results.hidden = display.value==='map' && Boolean(draw);
    if (draw) draw(byPlace, paths, true);
    buildTable();
    exportButton.disabled=!found.length;
    csvButton.disabled=!tableData.length;
    if (save) saveQuery(Object.fromEntries([...fields].map(([key,f])=>[key,f.value])));
  }
  // Export all matching rows, including pages beyond the one shown in the table.
  csvButton.onclick = () => {
    const cell = value => {
      let s=String(value??'');
      if (typeof value==='string' && /^\s*[=+\-@]/.test(s)) s="'"+s;
      return '"'+s.replaceAll('"','""')+'"';
    };
    const by=grouping.value;
    const rows = [by ? [by,'events','citations','first_year','last_year','id'] :
      ['date','kind','description','place','people','precision','latitude','longitude','public_ids','citation']];
    for (const r of tableData) {
      if (by) {
        const title = by==='person' ? name(personBy.get(r.key)) :
          by==='place' ? placeBy.get(r.key)?.name || 'No place supplied' : r.key || 'Unknown';
        rows.push([title,r.events,r.cited,r.first,r.last,by==='region'?'':r.key]);
      } else {
        rows.push([r.date,r.type,r.title,r.place?.name,r.matched.map(id=>name(personBy.get(id))).join(' | '),
          r.place?.precision,r.place?.latitude,r.place?.longitude,r.matched.join(' | '),r.url]);
      }
    }
    download('mapped-'+(by||'records')+'.csv', rows.map(row=>row.map(cell).join(',')).join('\r\n')+'\r\n','text/csv;charset=utf-8');
  };
  exportButton.onclick = () => download('mapped-records.json', JSON.stringify(found.map(r=>({
    date:r.date, kind:r.type, description:r.title, source:r.url, people:r.matched,
    place:r.place?.name, latitude:r.place?.latitude, longitude:r.place?.longitude, precision:r.place?.precision
  })),null,2)+'\n');
  fields.forEach(f=>f.addEventListener(f.tagName==='SELECT'?'change':'input',()=>filter()));
  tools.onreset = e => {
    e.preventDefault();
    fields.forEach(f=>{f.value='';});
    if (advanced) {first.reset(); other.reset();}
    filter();
  };
  filter(false);
};

/* Browse an area of the local map without losing the full record set or its unplaced rows. */
window.GenealogyRecordMap = api => {
  'use strict';
  const {host, tools, options, refinements, views, summary, results, detail,
    fields, clear, located, broad, filter} = api;
  const {node, anchor} = window.GenealogyReader;
  const control = key => fields.get(key);
  const area = control('region'), mode = control('source'), locationState = control('location');
  const layout = node('div', null, 'record-map-layout');
  const main = host.closest('main'), title = node('div', null, 'record-map-title');
  const sidebar = node('aside', null, 'record-map-panel');
  const geography = host.parentElement;
  const coverage = node('section', null, 'map-coverage');
  coverage.id = 'country-totals';
  const list = node('ol'), count = node('p', '', 'meta'), heading = node('h2', 'Explore the locations');
  const showMore = node('button','Show more locations');
  sidebar.setAttribute('aria-labelledby','map-list-title');
  list.id = 'r-map-locations'; heading.id = 'map-list-title'; count.id = 'r-map-view-count';
  sidebar.append(heading,count,detail,list,showMore);
  const controls = node('details',null,'map-tools');
  controls.append(node('summary','Record types, dates, table and downloads'));
  const other = node('div', null, 'reader-filters');
  other.append(mode.closest('label'),control('kind').closest('label'));
  controls.append(other,options,refinements,views);
  controls.open = refinements.open || [mode,control('view'),control('group'),control('kind')].some(input=>input.value);
  title.append(main.querySelector('.eyebrow'), main.querySelector('h1'));
  tools.prepend(title);
  tools.classList.add('record-map-toolbar');
  for (const [key,id] of [['q','q'],['region','country'],['from','from'],['to','to']]) control(key).id='r-map-'+id;
  clear.id='r-map-clear';
  const key = node('div',null,'record-map-key');
  key.append(node('span','Local point'),node('span','Broad location'));
  const overview = node('div',null,'record-map-summary'), total = node('strong');
  overview.append(total,summary,anchor('#country-totals','Country totals, including unplaced records'));
  host.before(tools,overview,key,layout,controls,results,coverage);
  layout.append(host,sidebar);
  window.GenealogyStreets(host,sidebar);
  const intro=main.querySelector(':scope > .lead'), links=main.querySelector(':scope > .reader-links');
  if (intro) controls.append(intro);
  if (links) geography.after(links);
  // Country totals count a citation once per region. When it is linked to several locations,
  // count its most specific supplied point, leaving each association available in the table.
  function totals(found) {
    const groups=new Map(), unique=new Set();
    for (const row of found) {
      const region=row.region, id=row.url||row;
      unique.add(id);
      if (!groups.has(region)) groups.set(region,new Map());
      const group=groups.get(region);
      const precision=!located(row.place)?0:broad.has(row.place.precision)?1:2;
      group.set(id,Math.max(group.get(id)??0,precision));
    }
    const table=node('table'), head=table.createTHead().insertRow(), body=table.createTBody();
    for (const label of ['Country or region','Local','Broad','Without coordinates','Total']) {
      const th=node('th',label);th.scope='col';head.append(th);
    }
    for (const [region,group] of [...groups].sort((a,b)=>b[1].size-a[1].size||a[0].localeCompare(b[0]))) {
      const tr=body.insertRow(), th=node('th'), button=node('button',region||'Place missing','map-area');
      button.type='button';th.scope='row';th.append(button);tr.append(th);
      button.onclick=()=>{
        area.value=region;
        if (!region) locationState.value='unknown';
        else if (locationState.value==='unknown') locationState.value='';
        if (!region) {control('view').value='table';controls.open=true;}
        filter();
        (region ? area : control('view')).focus();
      };
      const counts=[0,0,0];
      for (const precision of group.values()) counts[precision]++;
      for (const number of [...counts.reverse(),group.size]) tr.insertCell().textContent=number.toLocaleString();
    }
    const wrap=node('div',null,'table-wrap');wrap.append(table);
    total.textContent=unique.size.toLocaleString()+(unique.size===1?' matching record':' matching records');
    const lead=node('p',unique.size.toLocaleString()+' distinct events and citations. A citation can appear in more than one region.');
    const title=node('h2','Every record counts');title.id='coverage-title';table.setAttribute('aria-labelledby',title.id);
    coverage.replaceChildren(node('p','Complete catalogue coverage','eyebrow'),title,lead);
    if (found.length) coverage.append(wrap);
    else coverage.append(node('p','No matching records. Change the filters to see locations and country totals.'));
  }
  let places=[], visible=[], limit=30, requested=0, listed=false;
  const describe = (n,label) => n.toLocaleString()+' '+label+(n===1?'':'s');
  function showLocations() {
    const rows=[];
    for (const entry of visible.slice(0,limit)) {
      const li=node('li'), button=node('button');
      button.type='button';
      button.append(node('strong',entry.place.name),node('small',entry.caption));
      button.onclick=()=>{
        host.dispatchEvent(new CustomEvent('maplocate',{detail:entry.place}));
        host.dispatchEvent(new CustomEvent('placepicked',{detail:entry.place}));
        detail.tabIndex=-1;detail.focus();
      };
      li.append(button);rows.push(li);
    }
    list.replaceChildren(...rows);
    showMore.hidden=visible.length<=limit;
    count.textContent=visible.length.toLocaleString()+' of '+describe(places.length,'location')+' in view';
    if (!visible.length) count.textContent+=places.length?' · Fit places to return to the results.':' · See the table for unplaced records.';
  }
  showMore.onclick=()=>{
    const index=limit;limit+=30;showLocations();
    list.children[index]?.querySelector('button')?.focus();
  };
  function inView(box) {
    const within=box?places.filter(p=>p.x>=box.x&&p.x<=box.x+box.w&&p.y>=box.y&&p.y<=box.y+box.h):places;
    // Avoid replacing an active list (and its keyboard focus) during a small pan or resize.
    if (within.length===visible.length && within.every((p,i)=>p===visible[i]) && listed) return;
    listed=true;visible=within;limit=30;showLocations();
  }
  host.addEventListener('mapviewport',e=>{
    if (requested) cancelAnimationFrame(requested);
    requested=requestAnimationFrame(()=>{requested=0;inView(e.detail);});
  });
  return (found,points) => {
    layout.hidden=host.hidden;
    totals(found);
    places=[];
    for (const rows of points.values()) {
      const place=rows[0].place, citations=new Set(rows.filter(r=>r.url).map(r=>r.url)).size;
      const events=rows.filter(row=>!row.url).length;
      const caption=[describe(events,'event'),describe(citations,'citation'),place.precision].filter(Boolean).join(' · ');
      places.push({place,caption,n:rows.length,x:(place.longitude+180)*2.5,y:(90-place.latitude)*2.5});
    }
    places.sort((a,b)=>b.n-a.n||a.place.name.localeCompare(b.place.name));
    listed=false;inView();
  };
};

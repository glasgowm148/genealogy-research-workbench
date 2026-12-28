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
  key.append(node('span','Local point'),node('span','Broad location'),node('small','Numbers count record links at each location.'),
    anchor('#country-totals','Country totals, including unplaced records'));
  const overview = node('div',null,'record-map-summary'), total = node('strong');
  const browse=anchor('map.html?view=table','Browse all matching records','record-map-browse');
  if (api.draw) overview.append(total,summary,browse);
  else overview.append(total,summary);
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
    if (visible.length) count.textContent+=' · '+describe(visible.reduce((n,p)=>n+p.n,0),'record link');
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

// The record map counts associations, including separate links to a citation at
// different places. The country table still deduplicates citations by URL.
window.GenealogyRecordMap.pins = api => {
  'use strict';
  const {svg,svgEl}=api;
  const {node}=window.GenealogyReader;
  const labels=svgEl('g',{class:'map-place-labels','pointer-events':'none','aria-hidden':'true'});
  svg.append(labels);
  const key=node('div',null,'record-region-key');
  svg.after(key);
  const palette=['#2c6651','#94511f','#375c92','#72447d','#8f3d4b'];
  const other='#57625a';
  const colours=new Map();
  const count=group=>group.reduce((n,m)=>n+m.matched.length,0);
  const radius=n=>Math.min(25,7+2.1*Math.log2(1+n));
  let pins=[];
  function prepare(groups,scale) {
    if (!colours.size) {
      const regions=[...document.querySelectorAll('#r-map-country option')].map(o=>o.value).filter(Boolean);
      regions.forEach((region,i)=>colours.set(region,palette[i]||other));
    }
    const legend=new Map();
    pins=groups.map(({x,y,g,marker})=>{
      const n=count(g),r=radius(n),multiple=g.length>1;
      const group=multiple?marker:g[0].group;
      const point=group.querySelector('circle[role=button]');
      const broad=g.filter(m=>m.node.classList.contains('broad')).length;
      const regions=new Map();
      for(const m of g) {
        const region=m.matched[0].region;
        regions.set(region,(regions.get(region)||0)+m.matched.length);
      }
      const name=multiple?(regions.size===1?[...regions.keys()][0]:g.length+' locations'):g[0].p.name;
      const title=point.querySelector('title');
      const description=(multiple?title.textContent:g[0].label)+' · '+n.toLocaleString()+' record link'+(n===1?'':'s');
      title.textContent=description;point.setAttribute('aria-label',description);
      group.dataset.links=String(n);
      group.classList.toggle('all-broad',broad===g.length);
      group.querySelector('.map-record-ink')?.remove();
      const ink=svgEl('g',{class:'map-record-ink','pointer-events':'none','aria-hidden':'true',
        transform:`translate(${x} ${y}) scale(${scale})`});
      group.append(ink);
      const sections=new Map();
      if(broad<g.length)for(const [region,size] of regions){
        const colour=colours.get(region)||other;
        legend.set(colour,colour===other?'Other regions':region);
        sections.set(colour,(sections.get(colour)||0)+size);
      }
      if(sections.size>1){
        let angle=-Math.PI/2;
        const at=a=>[(r-1)*Math.cos(a),(r-1)*Math.sin(a)].join(' ');
        for(const [colour,size] of sections){
          const end=angle+2*Math.PI*size/n;
          ink.append(svgEl('path',{fill:colour,d:`M0 0L${at(angle)}A${r-1} ${r-1} 0 ${2*size>n?1:0} 1 ${at(end)}Z`}));
          angle=end;
        }
      }
      group.style.setProperty('--pin',sections.keys().next().value||'#faf4e5');
      if(broad&&broad<g.length)ink.append(svgEl('circle',{r:r+3,class:'map-broad-ring'}));
      if(n>1||broad){
        const label=n.toLocaleString();
        const text=svgEl('text',{class:'map-cluster-count','font-size':Math.min(11,(r-2)*3/label.length)});
        text.textContent=label;ink.append(text);
      }
      return {x,y,r,n,name,broad};
    }).sort((a,b)=>b.n-a.n);
    key.replaceChildren();
    for(const [colour,region] of legend){
      const item=node('span',region);item.style.setProperty('--pin',colour);key.append(item);
    }
    key.hidden=!legend.size;
  }
  const pen=typeof CanvasRenderingContext2D==='function'?document.createElement('canvas').getContext('2d'):null;
  if(pen)pen.font='11px sans-serif';
  const measure=s=>pen?pen.measureText(s).width:s.length*7;
  function position(box,scale) {
    labels.replaceChildren();
    labels.setAttribute('transform',`translate(${box.x} ${box.y}) scale(${scale})`);
    const w=box.w/scale,h=box.h/scale,occupied=[],visible=[];
    for(const pin of pins){
      const x=(pin.x-box.x)/scale,y=(pin.y-box.y)/scale;
      if(x>=-pin.r&&x<=w+pin.r&&y>=-pin.r&&y<=h+pin.r)visible.push({...pin,x,y});
    }
    for(const pin of visible.slice(0,80)){
      if(occupied.length>=(w<600?8:16))break;
      if(!pin.broad&&box.w>900/7)continue;
      const chars=Array.from(pin.name.slice(0,120)).slice(0,45);
      let label=chars.join('');
      while(chars.length&&measure(label)>Math.min(135,w-24)){chars.pop();label=chars.join('')+'…';}
      const width=measure(label)+12,x=pin.x-width/2,y=pin.y+pin.r+7,right=x+width,bottom=y+20;
      if(x<6||right>w-6||y<6||bottom>h-6)continue;
      if(occupied.some(b=>b.x<right+4&&b.right>x-4&&b.y<bottom+4&&b.bottom>y-4))continue;
      if(visible.some(p=>Math.hypot(Math.max(x-p.x,0,p.x-right),Math.max(y-p.y,0,p.y-bottom))<p.r+5))continue;
      occupied.push({x,y,right,bottom});
      const text=svgEl('text',{x:pin.x,y:y+14});
      text.textContent=label;
      labels.append(svgEl('rect',{x,y,width,height:20,rx:4}),text);
    }
  }
  return {radius,groupRadius:g=>radius(count(g)),prepare,position};
};

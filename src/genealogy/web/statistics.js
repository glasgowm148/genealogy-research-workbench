/* Each statistics tab is also a real destination in the script-free edition. */
(() => {
  'use strict';
  const nav = document.querySelector('.statistics-tabs');
  if (!nav) return;
  const {node, anchor, field, select, pager, download, saveQuery} = window.GenealogyReader;
  const params = new URLSearchParams(location.search);
  const tabs = [...nav.querySelectorAll('a')];
  const panels = tabs.map(a => document.getElementById(a.hash.slice(1)));
  const people = window.GENEALOGY_COHORTS.people.map(([id,name,url,year,given,surname,sex,birth,death]) =>
    ({id,name,url,year,given,surname,sex,birth,death}));
  const fmt = value => value.toLocaleString();
  const byName = (a,b) => a.localeCompare(b, undefined, {numeric:true});
  const person = p => anchor(p.url,p.name + (p.year ? ' · ' + p.year : ''));
  const sorted = map => [...map].sort(([a,x],[b,y]) => y.length-x.length || byName(a,b));
  const groupBy = (rows, key) => {
    const map = new Map();
    for (const p of rows) {
      const value = key(p);
      if (!value) continue;
      if (!map.has(value)) map.set(value,[]);
      map.get(value).push(p);
    }
    return map;
  };

  function graphic(tag, attributes, label) {
    const el = document.createElementNS('http://www.w3.org/2000/svg',tag);
    for (const [key,value] of Object.entries(attributes)) el.setAttribute(key,String(value));
    if (label) el.textContent=label;
    return el;
  }

  function show(i, focus = false) {
    tabs.forEach((tab, j) => {
      tab.setAttribute('aria-selected',String(i === j));
      tab.tabIndex = i === j ? 0 : -1;
      panels[j].hidden = i !== j;
    });
    if (focus) tabs[i].focus({preventScroll:true});
    if (nav.scrollWidth > nav.clientWidth) {
      const box = nav.getBoundingClientRect(), tab = tabs[i].getBoundingClientRect();
      if (tab.left < box.left) nav.scrollLeft += tab.left - box.left;
      else if (tab.right > box.right) nav.scrollLeft += tab.right - box.right;
    }
  }
  function activate(i) {
    if (location.hash !== tabs[i].hash) {
      try { history.pushState(history.state,'',tabs[i].hash); }
      catch (_) { location.hash = tabs[i].hash; }
    }
    show(i,true);
  }
  function follow(scroll = false) {
    const current = document.getElementById(location.hash.slice(1));
    const index = panels.indexOf(current?.closest('.statistics-view'));
    show(Math.max(index,0));
    if (index >= 0 && current !== panels[index]) {
      const details = current.closest('details');
      if (details) details.open = true;
      if (scroll) current.scrollIntoView({block:'start'});
    }
  }
  nav.setAttribute('role','tablist');
  tabs.forEach((tab,i) => {
    tab.id = panels[i].id + '-tab';
    tab.setAttribute('role','tab'); tab.setAttribute('aria-controls',panels[i].id);
    const panel = panels[i];
    panel.setAttribute('role','tabpanel'); panel.setAttribute('aria-labelledby',tab.id);
    panel.removeAttribute('aria-label'); panel.tabIndex = 0;
    tab.onclick = e => {
      if (e.button || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
      e.preventDefault(); activate(i);
    };
    tab.onkeydown = e => {
      const next = {ArrowLeft:(i+tabs.length-1)%tabs.length,ArrowRight:(i+1)%tabs.length,
                    End:tabs.length-1,Home:0,' ':i}[e.key];
      if (!Number.isInteger(next)) return;
      e.preventDefault(); activate(next);
    };
  });
  window.addEventListener('hashchange',() => follow(true));
  window.addEventListener('popstate',() => follow());
  follow(true);

  function makeTable(target, title, headings) {
    const wrap = node('div',null,'table-wrap');
    const table = node('table',null,'statistics-detail');
    table.append(node('caption', title));
    const head = table.createTHead().insertRow();
    for (const label of headings) {
      const th = node('th', label); th.scope='col'; head.append(th);
    }
    wrap.append(table); target.append(wrap);
    const body = table.createTBody();
    return (label,values) => {
      const tr = body.insertRow(), th = node('th');
      th.append(label);
      th.scope = 'row'; tr.append(th);
      values.forEach(v => tr.insertCell().textContent = typeof v === 'number' ? fmt(v) : v);
    };
  }

  function peopleList(target, label) {
    const heading = node('h3'), list = node('ul',null,'cohort-people');
    const results = node('section');
    const pages = pager(label,showPage);
    let matches = [];
    results.append(heading,list,pages.element); target.append(results); results.hidden = true;
    function showPage(page) {
      list.replaceChildren(...matches.slice(page*20,page*20+20).map(p => {
        const li=node('li');li.append(person(p));return li;
      }));
      pages.update(page,Math.ceil(matches.length/20));
    }
    return (name, rows) => {
      results.hidden = !rows.length;
      matches = [...rows].sort((a,b) => byName(a.name,b.name));
      heading.textContent = name + ' · ' + fmt(matches.length);
      showPage(0);
    };
  }

  const names = document.querySelector('[data-name-comparison]');
  const century = p => p.year ? Math.floor(p.year/100)*100 + 's' : 'Undated';
  const centuries = [...groupBy(people,century).keys()].sort(byName);
  const grouped = sorted(groupBy(people,p => p.given));
  if (grouped.length) {
    const query = node('input'); query.type='search';
    const results = node('div'), tools = node('div',null,'reader-filters');
    const pages = pager('First name comparisons', list);
    tools.append(field('Find a given name', query));
    const save = node('button','Export name counts'); tools.append(save);
    names.append(tools,results,pages.element);
    let matched;
    const numbers = group => {
      const totals = groupBy(group,century);
      return centuries.map(c => totals.get(c)?.length || 0);
    };
    function list(page) {
      results.replaceChildren();
      const row = makeTable(results,'First names by recorded birth century',['Name',...centuries,'Total']);
      for (const [name,group] of matched.slice(page*20,page*20+20)) row(name,[...numbers(group),group.length]);
      if (!matched.length) results.append(node('p','No matching names.'));
      pages.update(page,Math.ceil(matched.length/20));
      save.disabled = !matched.length;
    }
    save.onclick = () => download('names-by-century.json',JSON.stringify({
      centuries, names:matched.map(([name,group]) => ({name,counts:numbers(group),total:group.length}))
    },null,2)+'\n');
    query.oninput = () => {
      const fold = window.GenealogyReader.fold, term = fold(query.value.trim());
      matched = grouped.filter(([name]) => fold(name).includes(term));
      list(0);
    };
    query.oninput();
  } else names.parentElement.hidden = true;

  const time = document.querySelector('[data-generation-chart]');
  const periods = groupBy(people,p => p.year ? Math.floor(p.year/50)*50 : 'Undated');
  const band = n => n === 'Undated' ? n : n+'–'+(n+49);
  const legend = node('p','Each bar covers 50 years. Choose a bar to read the profiles.', 'meta');
  const timeline = node('ol',null,'cohort-bars');
  time.append(node('h3','Birth years by period'),legend,timeline);
  const pickPeriod = peopleList(time,'People born in this period');
  const max = [...periods.values()].reduce((n,g)=>Math.max(n,g.length),1);
  const generations = [...groupBy(people.filter(p=>p.year),p=>Math.floor(p.year/100)*100).entries()]
    .sort(([a],[b])=>a-b);
  if(generations.length){
    const figure = node('figure',null,'stat-sex-chart');
    const caption = node('figcaption','Recorded sex by birth century. Each bar uses the same scale.');
    const colours=['Female','Male','Other or unknown'];
    const peak=generations.reduce((n,[,rows])=>Math.max(n,rows.length),1);
    const chart=graphic('svg',{viewBox:'0 0 670 '+(54+generations.length*39),class:'stat-composition-svg',role:'img',
      'aria-label':'Recorded sex by century. The table below gives counts in 50-year periods.'});
    colours.forEach((name,i)=>{
      const x=[0,171,326][i];
      chart.append(graphic('rect',{x,y:6,width:16,height:16,'data-group':i}),graphic('text',{x:x+25,y:20},name));
    });
    generations.forEach(([year,rows],index)=>{
      const y=42+index*39, group=graphic('g',{});
      const f=rows.filter(p=>p.sex==='Female').length, m=rows.filter(p=>p.sex==='Male').length;
      let x=108;
      group.append(graphic('text',{x:0,y:y+18},year+'s'));
      [f,m,rows.length-f-m].forEach((n,i)=>{
        const width=n*465/peak;
        if(n){
          const rect=graphic('rect',{x,y,width,height:24,'data-group':i});
          rect.append(graphic('title',{},year+'s · '+colours[i]+' · '+fmt(n)));
          group.append(rect);
        }
        x+=width;
      });
      group.append(graphic('text',{x:659,y:y+18,'text-anchor':'end'},fmt(rows.length)));
      chart.append(group);
    });
    figure.append(caption,chart);
    time.append(figure);
  }
  const composition = makeTable(time,'Who makes up the generations?',
    ['Birth years','Female','Male','Other or unknown','Birth region known','Death region known']);
  const dated = [...periods].sort(([a],[b]) => byName(String(a),String(b)));
  for (const [key,group] of dated) {
    const button = node('button'), item = node('li'), track = node('span',null,'cohort-track'), fill = node('span');
    fill.style.width = 100*group.length/max + '%'; track.append(fill);
    button.append(node('span',band(key)),track,node('strong',fmt(group.length)));
    button.setAttribute('aria-pressed','false');
    button.onclick = () => {
      const expand = button.getAttribute('aria-pressed') !== 'true';
      for (const b of timeline.querySelectorAll('button')) b.setAttribute('aria-pressed','false');
      button.setAttribute('aria-pressed',String(expand));
      pickPeriod(band(key),expand ? group : []);
    };
    item.append(button); timeline.append(item);
    const f = group.filter(p => p.sex === 'Female').length, m = group.filter(p => p.sex === 'Male').length;
    composition(band(key),[f,m,group.length-f-m,group.filter(p=>p.birth).length,group.filter(p=>p.death).length]);
  }

  const families=document.querySelector('[data-branch-comparison]');
  async function showFamilies(){
    if(!families.open||families.hasAttribute('aria-busy'))return;
    families.setAttribute('aria-busy','true');
    try{
      const groups=await window.GenealogyReader.loadScript('data/map-families','GENEALOGY_MAP_FAMILIES');
      const index=new Map(people.map(p=>[p.id,p]));
      const rows=groups.map(([id,title,members])=>{
        const profiles=members.map(key=>index.get(key)).filter(Boolean);
        const years=profiles.map(p=>p.year).filter(Boolean).sort((a,b)=>a-b);
        const regions=new Set(profiles.map(p=>p.birth).filter(Boolean));
        const words=[title,...profiles.map(p=>p.name),...regions].join(' ');
        return {id,title,words:window.GenealogyReader.fold(words),size:profiles.length,
          first:years[0]||'—',last:years.at(-1)||'—',regions:regions.size};
      });
      const tools=node('div',null,'reader-filters'),results=node('div');
      const query=node('input');query.type='search';
      const order=select([['size','Largest first'],['first','Earliest first'],['name','Name']]);
      tools.append(field('Find a branch, person or region',query),field('Order branches by',order));
      const pages=pager('Family branch comparisons',draw);
      families.append(tools,results,pages.element);
      function draw(page=0){
        const words=window.GenealogyReader.fold(query.value).split(/\s+/).filter(Boolean);
        const shown=rows.filter(row=>words.every(w=>row.words.includes(w)));
        shown.sort((a,b)=>(order.value==='size'?b.size-a.size:order.value==='first'?
          (Number(a.first)||Infinity)-(Number(b.first)||Infinity):0)||byName(a.title,b.title));
        results.replaceChildren();
        const add=makeTable(results,fmt(shown.length)+' of '+fmt(rows.length)+' family branches',
          ['Branch','People','Earliest birth','Latest birth','Birth regions']);
        for(const r of shown.slice(page*20,page*20+20)){
          add(anchor('branches/g-'+r.id+'.html',r.title),[r.size,r.first,r.last,r.regions]);
        }
        pages.update(page,Math.ceil(shown.length/20));
      }
      query.oninput=order.onchange=()=>draw();
      draw();
      families.removeEventListener('toggle',showFamilies);
    }catch(_){ /* The family index link still works without the optional data file. */ }
    finally{families.removeAttribute('aria-busy');}
  }
  families?.addEventListener('toggle',showFamilies);

  const journeys = document.querySelector('[data-journey-chart]');
  const known = people.filter(p => p.birth && p.death);
  if (!known.length) {
    journeys.append(node('p','No profiles have a region at both ends of life.','empty-state'));
    return;
  }
  const filters = node('div',null,'reader-filters');
  function region(key,label) {
    const values = [...groupBy(known,p=>p[key]).keys()].sort(byName);
    const input = select([['','All regions'], ...values.map(v=>[v,v])]);
    input.name = key + 'Region';
    if (values.includes(params.get(input.name))) input.value = params.get(input.name);
    filters.append(field(label,input));
    return input;
  }
  const birth = region('birth','Birth region'), death = region('death','Death region');
  const diagram = node('div',null,'journey-flows'), count = node('p',null,'reader-count');
  count.setAttribute('role','status');
  const reset = node('button','Clear regions');
  const exportRows = node('button','Export journeys');
  const pages = pager('Birth and death region pairs',draw);
  filters.append(reset,exportRows);
  const positions=new Map(Object.entries(JSON.parse(journeys.dataset.regionPoints||'{}')));
  const figure=node('figure',null,'stat-region-map'), caption=node('figcaption');
  const atlas=graphic('svg',{viewBox:'0 0 900 450',role:'img','aria-label':'Schematic connections between birth and death regions'});
  figure.append(caption,atlas);
  journeys.append(node('h3','How the regions connect'),filters,count,figure,diagram,pages.element);
  function plot(rows) {
    atlas.replaceChildren(graphic('image',{href:'assets/world.svg',width:900,height:450}));
    const marks=new Map();
    for(const [label,group] of rows){
      const {birth,death}=group[0], from=positions.get(birth), to=positions.get(death);
      if (!from || !to || birth===death || marks.size>=6) continue;
      const [x,y]=from,[u,v]=to;
      const arc=graphic('g',{}), width=2+7*Math.sqrt(group.length/rows[0][1].length);
      const bend=Math.min(115,Math.hypot(u-x,v-y)*.28);
      const mid=(y+v)/2;
      const controlY=mid+(mid<bend+12?bend:-bend);
      arc.append(graphic('title',{},label+' · '+fmt(group.length)),
        graphic('path',{d:`M${x},${y} Q${(x+u)/2},${controlY} ${u},${v}`,'stroke-width':width}),
        graphic('circle',{cx:x,cy:y,r:8}),graphic('circle',{cx:u,cy:v,r:8}));
      atlas.append(arc);
      marks.set(label,arc);
    }
    figure.hidden=!marks.size;
    caption.textContent=fmt(marks.size)+' mapped pairs on this page. Birth regions are shown in ochre and death regions in green. '+
      'Each point represents the place with the most mapped events in its region. Arcs show endpoint pairs only.';
    return marks;
  }
  const pick = peopleList(journeys,'People in this pair of regions');
  let pairs, selected;
  function draw(page) {
    const max = pairs[0]?.[1].length || 1;
    diagram.replaceChildren();
    pick('',[]);
    const rows=pairs.slice(page*12,page*12+12);
    const marks=plot(rows);
    for (const [label,group] of rows) {
      const b = node('button');
      b.setAttribute('aria-pressed','false');
      const line = node('span',null,'flow-line');
      line.style.setProperty('--weight',Math.max(2,Math.round(group.length * 22 / max))+'px');
      line.append(node('strong',fmt(group.length)));
      b.append(node('span',group[0].birth),line,node('span',group[0].death));
      b.setAttribute('aria-label',label+' · '+fmt(group.length));
      b.onclick = () => {
        const expand = b.getAttribute('aria-pressed') !== 'true';
        diagram.querySelectorAll('button').forEach(el=>el.setAttribute('aria-pressed','false'));
        b.setAttribute('aria-pressed',String(expand));
        for (const [key,mark] of marks) mark.classList.toggle('is-active',expand && key===label);
        pick(label,expand ? group : []);
      };
      diagram.append(b);
    }
    pages.update(page,Math.ceil(pairs.length/12));
  }
  function filter(save=false) {
    selected = known.filter(p=>(!birth.value || birth.value===p.birth) && (!death.value || death.value===p.death));
    pairs = sorted(groupBy(selected, p => p.birth+' → '+p.death));
    count.textContent = fmt(selected.length)+' of '+fmt(known.length)+' people with both regions recorded';
    exportRows.disabled = !selected.length;
    draw(0);
    if (save) saveQuery({birthRegion:birth.value, deathRegion:death.value});
  }
  reset.onclick = () => {birth.value=death.value='';filter(true);birth.focus();};
  birth.onchange=death.onchange=()=>filter(true);
  exportRows.onclick = () => download('journey-regions.json',JSON.stringify(
    selected.map(({id,name,url,birth,death})=>({id,name,url,birth,death})),null,2)+'\n');
  filter();
})();

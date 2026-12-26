/* One public reference index feeds both the complete library and the subset
   with no person attached. Preserve ordinary source anchors further down. */
(() => {
  'use strict';
  const box=document.querySelector('[data-references]');
  const data=window.GENEALOGY_DIRECTORY;
  if (!box||!data?.rows?.length) return;
  const {node,field,select,anchor,fold,saveQuery,download,root}=window.GenealogyReader;
  const other=box.dataset.references==='other';
  const group=box.dataset.collection;
  const rows=data.rows.filter(r=>(!other||r.tags.use!=='Linked to people')&&(!group||r.collection===group));
  const params=new URLSearchParams(location.search);
  const search=new Map(rows.map(r=>[r,fold([r.title,r.detail,r.year,r.terms,...Object.values(r.tags||{})].join(' '))]));
  const controls=node('form',null,'reader-filters reference-search'), filters=new Map();
  controls.setAttribute('role','search');
  controls.setAttribute('aria-label',other?'Find other references':'Find a collected reference');
  function add(key,label,input) {
    input.name='ref_'+key;
    let value=params.get(input.name);
    if(value===null&&!other&&['q','sort','from','to'].includes(key)){
      value=params.get(key);
      if(group && key==='sort' && ['name','-name'].includes(value))value=value.replace('name','people');
    }
    if (value!==null) {
      input.value=value;
      if (input.tagName==='SELECT'&&input.selectedIndex<0) input.selectedIndex=0;
    }
    filters.set(key,input);controls.append(field(label,input));
    input.addEventListener(input.tagName==='SELECT'?'change':'input',()=>refresh());
    return input;
  }
  const q=add('q','Search references',node('input'));q.type='search';q.placeholder='Name, place, title or locator';
  const choices=[];
  for (const [key,label] of Object.entries(data.facets)) {
    const values=[...new Set(rows.map(r=>r.tags[key]).filter(Boolean))].sort((a,b)=>a.localeCompare(b));
    if (!values.length||(group&&key==='type'&&values.length===1)||(other&&key==='use'&&values.length===1)) continue;
    choices.push([key,add(key,label,select([['','All'],...values.map(v=>[v,v])]))]);
  }
  const low=add('from','First year',node('input')),high=add('to','Last year',node('input'));
  for (const n of [low,high]) {n.type='number';n.min=1;n.max=9999;}
  const order=add('sort','Reference order',select([
    ['','Oldest first'],['-date','Newest first'],['name','Record A–Z'],['-name','Record Z–A'],
    ['collection','Collection A–Z'],['-collection','Collection Z–A'],['people','People A–Z'],['-people','People Z–A']
  ]));
  const clear=node('button','Clear reference filters'),save=node('button','Export references');
  clear.type='reset';save.type='button';controls.append(clear,save);
  const status=node('p','','reader-count');status.setAttribute('role','status');
  const wrap=node('div',null,'table-wrap'),table=node('table',null,'reference-table');
  const caption=node('caption',other?'References without a named subject':'Collected references');
  table.append(caption);
  const head=table.createTHead().insertRow(),body=table.createTBody();
  const sorters=[];
  for (const [label,key] of [['Year','date'],['Record','name'],['Collection','collection'],['People','people']]) {
    const th=node('th');th.scope='col';
    const button=node('button',label);button.type='button';button.className='reference-sort';
    button.onclick=()=>{
      const current=order.value||'date';
      order.value=current===key?'-'+key:key==='date'?'':key;
      refresh();
    };
    th.append(button);head.append(th);sorters.push([key,th]);
  }
  wrap.append(table);
  const more=node('button','Show more references');more.type='button';
  const size=other?6:40;
  let found=[],limit=size,shared=()=>true;
  const compact=node('ul',null,'reference-summary');
  const count=box.querySelector('#other-refs span');
  if(other){
    const facts=new Map(Object.values(window.GENEALOGY_RECORD_FACETS||{}).map(f=>[f[4],f]));
    const places=new Map(rows.map(r=>[r,(facts.get(r.url)?.[7]||[]).map(fold)]));
    let last='',lastMembers;
    window.GenealogyReader.filterReferences=(words,locations,from,to,selection,place)=>{
      const key=JSON.stringify([words,locations,from,to,selection?.place,place]);
      if(key===last&&lastMembers===selection?.members)return;
      last=key;lastMembers=selection?.members;
      shared=r=>{
        const f=facts.get(r.url);
        return (!selection||selection.matches(f?.[3],f?.[5]||[]))&&(!place||f?.[5]?.includes(place))&&
          (from==null||r.year>=from)&&(to==null||r.year<=to)&&
          (!locations.length||places.get(r).some(name=>locations.every(term=>name.includes(term))))&&
          words.every(term=>search.get(r).includes(term)||places.get(r).some(p=>p.includes(term)));
      };
      refresh(false);
    };
  }
  function item(r) {
    const tr=body.insertRow();
    const cell=(label)=>{const td=tr.insertCell();td.setAttribute('data-label',label);return td;};
    cell('Year').append(r.year||'—');
    const title=cell('Record');title.append(anchor(root+r.url,r.title));
    if (r.url.startsWith('references/r-')) title.append(window.GenealogyReader.peek('record',r.url,r.title));
    if (r.detail) title.append(node('p',r.detail,'meta'));
    const collection=cell('Collection');collection.append(r.tags.type||'Other');
    collection.append(node('p',[r.tags.repository,r.tags.area,r.tags.quality,r.tags.status].filter(Boolean).join(' · '),'meta'));
    const people=cell('People');
    if (!r.links?.length) people.append(r.tags.use||'—');
    else {
      for (const [url,title] of r.links) {
        if (people.childNodes.length) people.append(', ');
        people.append(anchor(root+url,title));
        if (url.startsWith('people/p-')) people.append(window.GenealogyReader.peek('person',url,title));
      }
    }
  }
  function draw(start=0) {
    if (!start) {body.replaceChildren();compact.replaceChildren();}
    const batch=found.slice(start,limit);
    batch.forEach(item);
    if(other){
      count.textContent=found.length.toLocaleString();
      for(const r of batch){
        const li=node('li');
        li.append(anchor(root+r.url,r.title),' · '+[r.year,r.tags.status||r.tags.use].filter(Boolean).join(' · '));
        compact.append(li);
      }
    }
    status.textContent=found.length?`${Math.min(limit,found.length).toLocaleString()} shown · ${found.length.toLocaleString()} of ${rows.length.toLocaleString()} references`:
       low.value&&high.value&&+low.value>+high.value?'The first year must come before the last year.':'No references match these filters.';
    save.disabled=!found.length;wrap.hidden=!found.length;more.hidden=limit>=found.length;
  }
  const records=anchor(root+'records.html','Search records and references together');
  const all=anchor(root+'sources.html','Search all collections');
  const cross=node('nav',null,'reader-links cross-search');
  cross.setAttribute('aria-label','Search across collections');
  cross.append(records,all);
  const periods=[];
  const chart=node('div',null,'reference-periods');
  function timeline(){
    const dates=rows.map(r=>r.year).filter(Number.isFinite);
    if(!dates.length)return;
    let first=Infinity,last=-Infinity;
    for(const year of dates){first=Math.min(first,year);last=Math.max(last,year);}
    if(first===last)return;
    const step=[1,2,5,10,25,50,100,250,500,1000].find(n=>(last-first)/n<24)||1000;
    const bars=node('div',null,'reference-bars');
    for(let start=Math.floor(first/step)*step;start<=last;start+=step){
      const from=Math.max(first,start),to=Math.min(last,start+step-1);
      const label=from===to?String(from):from+'–'+to;
      const button=node('button');button.type='button';
      const bar=node('span');bar.setAttribute('aria-hidden','true');
      button.append(bar,node('small',label));
      button.onclick=()=>{
        const reset=button.getAttribute('aria-pressed')==='true';
        low.value=reset?'':from;high.value=reset?'':to;
        refresh();
      };
      periods.push({from,to,label,button,bar});
      bars.append(button);
    }
    chart.append(node('p','Dated references · Select a period to narrow the list.','meta'),bars);
  }
  function updateChart(eligible){
    if(!periods.length)return;
    const totals=periods.map(({from,to})=>eligible.reduce((n,r)=>n+(r.year>=from&&r.year<=to?1:0),0));
    const max=Math.max(1,...totals);
    periods.forEach(({from,to,label,button,bar},i)=>{
      const pressed=low.value===String(from)&&high.value===String(to);
      button.disabled=!totals[i]&&!pressed;
      button.setAttribute('aria-pressed',String(pressed));
      button.title=label+' · '+totals[i]+' references';
      button.setAttribute('aria-label',button.title);
      bar.style.height=(60*totals[i]/max)+'px';
      bar.textContent=totals[i]||'';
    });
  }
  function refresh(persist=true) {
    const tokens=fold(q.value).trim().split(/\s+/).filter(Boolean);
    const chosen=choices.filter(([,input])=>input.value);
    const key=(order.value||'date').replace(/^-/,'');
    const dir=order.value.startsWith('-')?-1:1;
    const eligible=rows.filter(r=>shared(r)&&tokens.every(t=>search.get(r).includes(t))&&
      chosen.every(([k,input])=>r.tags[k]===input.value));
    if(!other){
      updateChart(eligible);
      for(const [a,path,prefix] of [[records,'records.html',''],[all,'sources.html','ref_']]){
        const query=new URLSearchParams();
        for(const [k,input] of [['q',q],['from',low],['to',high]])if(input.value)query.set(prefix+k,input.value);
        a.setAttribute('href',root+path+(query.size?'?'+query:''));
      }
    }
    found=eligible.filter(r=>(!low.value||r.year>=+low.value)&&(!high.value||r.year<=+high.value));
    const word=r=>key==='name'?r.title:key==='people'?r.links?.[0]?.[1]||'':group?r.tags.repository||r.tags.type||'':r.tags.type||'';
    if (order.value) found.sort((a,b)=>{
      if (key==='date') return Number(!a.year)-Number(!b.year)||dir*((a.year||0)-(b.year||0));
      const x=word(a),y=word(b);
      return Number(!x)-Number(!y)||dir*x.localeCompare(y);
    });
    for (const [name,th] of sorters) {
      if (name===key) th.setAttribute('aria-sort',dir===1?'ascending':'descending');
      else th.removeAttribute('aria-sort');
    }
    if (persist) {
      const state=Object.fromEntries([...filters.values()].map(n=>[n.name,n.value]));
      if (!other) {state.q='';state.sort='';state.from='';state.to='';}
      saveQuery(state);
    }
    limit=size;draw();
  }
  controls.onsubmit=e=>e.preventDefault();
  controls.onreset=e=>{e.preventDefault();for (const input of filters.values()) input.value='';refresh();q.focus();};
  more.onclick=()=>{
    const start=limit;limit+=other?20:size;draw(start);
    const target=other?compact.children[start]:body.rows[start];
    target?.querySelector('a')?.focus();
  };
  save.onclick=()=>download('references.json',JSON.stringify(found.map(({title,detail,url,tags,year,links})=>
    ({title,detail,url,tags,year,links})),null,2)+'\n');
  if(other){
    const details=node('details'),summary=node('summary','Refine or export these references');
    details.open=!document.querySelector('[data-records-filters]')||[...filters.values()].some(input=>input.value);
    details.append(summary,controls,wrap);
    box.append(compact,status,more,details);
  }else {
    timeline();
    if(!group)all.remove();
    const details=node('details',null,'reference-filters');
    details.open=true;
    details.append(node('summary','Filters'),controls);
    box.append(chart,details,cross,status,wrap,more);
  }
  refresh(false);
})();

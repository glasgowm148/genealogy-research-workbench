/* One public reference index feeds both the complete library and the subset
   with no person attached. Preserve ordinary source anchors further down. */
(() => {
  'use strict';
  const box=document.querySelector('[data-references]');
  const data=window.GENEALOGY_DIRECTORY;
  if (!box||!data?.rows?.length) return;
  const {node,field,select,anchor,fold,saveQuery,download}=window.GenealogyReader;
  const other=box.dataset.references==='other';
  const rows=data.rows.filter(r=>!other||r.tags.use!=='Linked to people');
  const params=new URLSearchParams(location.search);
  const search=new Map(rows.map(r=>[r,fold([r.title,r.detail,r.year,r.terms,...Object.values(r.tags||{})].join(' '))]));
  const controls=node('form',null,'reader-filters reference-search'), filters=new Map();
  controls.setAttribute('role','search');
  controls.setAttribute('aria-label',other?'Find other references':'Find a collected reference');
  function add(key,label,input) {
    input.name='ref_'+key;
    const value=params.get(input.name)??(!other&&['q','sort'].includes(key)?params.get(key):null);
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
    if (!values.length||(other&&key==='use'&&values.length===1)) continue;
    choices.push([key,add(key,label,select([['','All'],...values.map(v=>[v,v])]))]);
  }
  const low=add('from','First year',node('input')),high=add('to','Last year',node('input'));
  for (const n of [low,high]) {n.type='number';n.min=1;n.max=9999;}
  const order=add('sort','Reference order',select([
    ['','Oldest first'],['-date','Newest first'],['name','Record A–Z'],['-name','Record Z–A'],
    ['collection','Collection'],['people','People A–Z']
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
      order.value=key==='date'?order.value===''?'-date':'':key==='name'&&order.value==='name'?'-name':key;
      refresh();
    };
    th.append(button);head.append(th);sorters.push([key,th]);
  }
  wrap.append(table);
  const more=node('button','Show more references');more.type='button';
  const size=40;
  let found=[],limit=size;
  function item(r) {
    const tr=body.insertRow();
    const cell=(label)=>{const td=tr.insertCell();td.setAttribute('data-label',label);return td;};
    cell('Year').append(r.year||'—');
    const title=cell('Record');title.append(anchor(r.url,r.title));
    if (r.url.startsWith('references/r-')) title.append(window.GenealogyReader.peek('record',r.url,r.title));
    if (r.detail) title.append(node('p',r.detail,'meta'));
    const collection=cell('Collection');collection.append(r.tags.type||'Other');
    collection.append(node('p',[r.tags.repository,r.tags.area,r.tags.quality,r.tags.status].filter(Boolean).join(' · '),'meta'));
    const people=cell('People');
    if (!r.links?.length) people.append(r.tags.use||'—');
    else {
      for (const [url,title] of r.links) {
        if (people.childNodes.length) people.append(', ');
        people.append(anchor(url,title));
        if (url.startsWith('people/p-')) people.append(window.GenealogyReader.peek('person',url,title));
      }
    }
  }
  function draw(start=0) {
    if (!start) body.replaceChildren();
    found.slice(start,limit).forEach(item);
    status.textContent=found.length?`${Math.min(limit,found.length).toLocaleString()} shown · ${found.length.toLocaleString()} of ${rows.length.toLocaleString()} references`:
       low.value&&high.value&&+low.value>+high.value?'The first year must come before the last year.':'No references match these filters.';
    save.disabled=!found.length;wrap.hidden=!found.length;more.hidden=limit>=found.length;
  }
  function refresh(persist=true) {
    const tokens=fold(q.value).trim().split(/\s+/).filter(Boolean);
    const chosen=choices.filter(([,input])=>input.value);
    const key=(order.value||'date').replace(/^-/,'');
    const dir=order.value.startsWith('-')?-1:1;
    found=rows.filter(r=>tokens.every(t=>search.get(r).includes(t))&&
      chosen.every(([k,input])=>r.tags[k]===input.value)&&
      (!low.value||r.year>=+low.value)&&(!high.value||r.year<=+high.value));
    const word=r=>key==='name'?r.title:key==='people'?r.links?.[0]?.[1]||'':r.tags.type||'';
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
      if (!other) {state.q='';state.sort='';}
      saveQuery(state);
    }
    limit=size;draw();
  }
  controls.onsubmit=e=>e.preventDefault();
  controls.onreset=e=>{e.preventDefault();for (const input of filters.values()) input.value='';refresh();q.focus();};
  more.onclick=()=>{const start=limit;limit+=size;draw(start);body.rows[start]?.querySelector('a')?.focus();};
  save.onclick=()=>download('references.json',JSON.stringify(found.map(({title,detail,url,tags,year,links})=>
    ({title,detail,url,tags,year,links})),null,2)+'\n');
  box.append(controls,status,wrap,more);
  refresh(false);
})();

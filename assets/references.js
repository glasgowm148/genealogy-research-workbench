/* One public reference index feeds both the complete library and the subset
   with no person attached. Preserve ordinary source anchors further down. */
(async () => {
  'use strict';
  const box=document.querySelector('[data-references]');
  if(!box)return;
  const {node,field,select,anchor,fold,saveQuery,download,root,loadScript}=window.GenealogyReader;
  const other=box.dataset.references==='other';
  // The records page may have changed its filters while the reference index
  // was loading. Keep only the most recent selection, including across a retry.
  let pending,data;
  if(other)window.GenealogyReader.filterReferences=(...args)=>{pending=args;};
  const loading=node('p',null,'reference-loading');
  loading.setAttribute('role','status');box.append(loading);
  while(!data){
    loading.textContent='Loading the source list…';
    box.setAttribute('aria-busy','true');
    try{
      data=await loadScript('data/references-directory','GENEALOGY_DIRECTORY',
        value=>Array.isArray(value?.rows)&&value.facets,15000);
    }catch{
      box.removeAttribute('aria-busy');
      const retry=node('button','Try again');retry.type='button';
      loading.replaceChildren('The interactive list could not be loaded. ',
        anchor(root+'references.html','Browse the reference index'),' ',retry);
      await new Promise(resolve=>retry.addEventListener('click',resolve,{once:true}));
    }
  }
  box.removeAttribute('aria-busy');loading.remove();
  if(!data.rows.length)return;
  const group=box.dataset.collection;
  const rows=data.rows.filter(r=>(!other||r.tags.use!=='Linked to people')&&(!group||r.collection===group));
  const params=new URLSearchParams(location.search);
  // A title can describe more than one public source. Keep a bookmark on its own source.
  const sourceNames=new Map(), duplicates=new Set();
  for(const {source} of rows){
    if(!source)continue;
    if(sourceNames.has(source[1])&&sourceNames.get(source[1])!==source[0])duplicates.add(source[1]);
    sourceNames.set(source[1],source[0]);
  }
  const sourceLabel=source=>source?(duplicates.has(source[1])?source[1]+' · '+source[0]:source[1]):'';
  // Older collection links use unprefixed filters, including named date intervals.
  const aliases=['q','sort','from','to','cat','coll','country','provider','century','decade','year','period','linked','level','ev','id'];
  const normalized=value=>fold(value).replace(/[^\p{L}\p{N}]+/gu,' ').trim();
  if (!other) {
    function translate(key, value) {
      const name='ref_'+key;
      if (value && !params.has(name)) params.set(name,value);
    }
    for(const name of ['q','from','to','id'])translate(name,params.get(name));
    const sort=params.get('sort');
    if(sort)translate('sort',['name','-name'].includes(sort)?sort.replace('name','people'):sort);
    const choice=(key, value)=>{
      if(!value)return;
      const match=rows.find(r=>r.tags[key]===value)||rows.find(r=>normalized(r.tags[key])===normalized(value));
      translate(key,match?.tags[key]||value);
    };
    choice('area',params.get('country')==='unresolved'?'Not recorded':params.get('country'));
    choice('repository',params.get('provider'));
    choice('quality',params.get('level'));
    const slug=params.get('cat');
    choice('type',rows.find(r=>r.collection===slug)?.tags.type||slug);
    const collection=params.get('coll');
    if(collection){
      const entry=rows.find(r=>r.source?.[0]===collection)||
        rows.find(r=>r.source&&normalized(r.source[1])===normalized(collection));
      if(entry)translate('source',sourceLabel(entry.source));
      else if(rows.some(r=>r.collection===collection))choice('type',rows.find(r=>r.collection===collection).tags.type);
      else translate('source',collection);
    }
    const held=new Map([['i','Image or document'],['t','Transcription'],['r','Record entry'],['m','Matching record found'],['c','Citation only']]);
    const profiles=new Map([['yes','Linked profile'],['pending','Profile pending'],['no','No profile']]);
    choice('held',held.get(params.get('ev'))||params.get('ev'));
    choice('profile',profiles.get(params.get('linked'))||params.get('linked'));
    const periods=new Map([['before-1800',['','1799']],['1800-1849',['1800','1849']],['1850-1899',['1850','1899']],
      ['1900-1949',['1900','1949']],['1950-onwards',['1950','']]]);
    let range=periods.get(params.get('period'));
    if(params.get('period')==='undated')translate('dated','Undated');
    for(const [key,length] of [['century',100],['decade',10],['year',1]]){
      const value=params.get(key);
      if(key==='year'&&value==='undated')translate('dated','Undated');
      else if(/^\d{1,4}s?$/.test(value||'')){
        const year=parseInt(value,10);
        range=[String(year),String(year+length-1)];
      }
    }
    if(range){translate('from',range[0]);translate('to',range[1]);}
  }
  function facet(row,key) {
    if(key==='source')return sourceLabel(row.source);
    if(key==='dated')return row.year==null?'Undated':'Dated';
    if(key==='repository'||key==='area')return row.tags[key]||'Not recorded';
    if(key==='quality')return row.tags[key]||'Not assessed';
    return row.tags[key]||'';
  }
  const search=new WeakMap();
  function searchable(r){
    if(!search.has(r))search.set(r,fold([r.title,r.detail,r.year,r.terms,r.record_id,r.record_place?.[1],
      r.source?.[1],...(r.links||[]).map(link=>link[1]),...Object.values(r.tags||{})].join(' ')));
    return search.get(r);
  }
  const controls=node('form',null,'reader-filters reference-search'), filters=new Map(),labels=new Map();
  controls.setAttribute('role','search');
  controls.setAttribute('aria-label',other?'Find other references':'Find a collected reference');
  function add(key,label,input) {
    input.name='ref_'+key;
    labels.set(key,label);
    const value=params.get(input.name);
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
  const facets=other ? data.facets : {...data.facets,source:'Source collection',dated:'Date available'};
  for (const [key,label] of Object.entries(facets)) {
    const values=[...new Set(rows.map(r=>facet(r,key)).filter(Boolean))].sort((a,b)=>a.localeCompare(b));
    const value=params.get('ref_'+key);
    if (value&&!values.includes(value)) values.unshift(value);
    if (!value&&(!values.length||(group&&key==='type'&&values.length===1)||(other&&key==='use'&&values.length===1))) continue;
    choices.push([key,add(key,label,select([['','All'],...values.map(v=>[v,v])]))]);
  }
  const record=params.get('ref_id')?add('id','Reference ID',node('input')):null;
  const low=add('from','First year',node('input')),high=add('to','Last year',node('input'));
  for (const n of [low,high]) {n.type='number';n.min=1;n.max=9999;}
  const order=add('sort','Reference order',select([
    ['','Oldest first'],['-date','Newest first'],['name','Record A–Z'],['-name','Record Z–A'],
    ['place','Place A–Z'],['-place','Place Z–A'],['collection','Collection A–Z'],['-collection','Collection Z–A'],['people','Surname A–Z'],['-people','Surname Z–A']
  ]));
  const active=node('div',null,'reference-active'), filterTitle=node('summary','Filters');
  const showFilters=()=>{
    const visible=[];
    for(const [key,input] of filters) {
      if(!input.value||key==='sort')continue;
      const button=node('button',labels.get(key)+' · '+input.value+' ×');
      button.type='button';
      button.setAttribute('aria-label','Remove '+labels.get(key)+' filter · '+input.value);
      button.onclick=()=>{
        input.value='';refresh();
        const target=active.querySelector('button');
        if(target)target.focus();
        else q.focus();
      };
      visible.push(button);
    }
    filterTitle.textContent=visible.length?'Filters · '+visible.length+' active':'Filters';
    active.replaceChildren(...visible);
    active.hidden=!visible.length;
  };
  const clear=node('button','Clear reference filters'),save=node('button','Export references');
  clear.type='reset';save.type='button';controls.append(clear,save);
  const status=node('p','','reader-count');status.setAttribute('role','status');
  const wrap=node('div',null,'table-wrap'),table=node('table',null,'reference-table');
  const caption=node('caption',other?'References without a named subject':'Collected references');
  table.append(caption);
  const head=table.createTHead().insertRow(),body=table.createTBody();
  const sorters=[];
  for (const [label,key] of [['Year','date'],['Record','name'],['People','people'],['Place','place'],['Source','collection']]) {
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
    const places=new Map(rows.map(r=>[r,(facts.get(r.url)?.[7] || (r.record_place?[r.record_place[1]]:[])).map(fold)]));
    let last='',lastMembers;
    window.GenealogyReader.filterReferences=(words,locations,from,to,selection,place)=>{
      const key=JSON.stringify([words,locations,from,to,selection?.place,place]);
      if(key===last&&lastMembers===selection?.members)return;
      last=key;lastMembers=selection?.members;
      shared=r=>{
        const f=facts.get(r.url);
        const ids=f?.[5] || (r.record_place_id?[r.record_place_id]:[]);
        return (!selection||selection.matches(f?.[3],ids))&&(!place||ids.includes(place))&&
          ((from==null||r.year>=from)&&(to==null||r.year<=to)||from!=null&&from===to&&r.other_years?.includes(from))&&
          (!locations.length||places.get(r).some(name=>locations.every(term=>name.includes(term))))&&
          words.every(term=>searchable(r).includes(term)||places.get(r).some(p=>p.includes(term)));
      };
      refresh(false);
    };
  }
  function item(r) {
    const tr=body.insertRow();
    const cell=(label)=>{const td=tr.insertCell();td.setAttribute('data-label',label);return td;};
    cell('Year').append(r.dates||r.year||'—');
    const title=cell('Record');title.append(anchor(root+r.url,r.title));
    if (r.url.startsWith('references/r-')) title.append(window.GenealogyReader.peek('record',r.url,r.title));
    if (r.detail) title.append(node('p',r.detail,'meta'));
    const people=cell('People');
    if (!r.links?.length) people.append(r.tags.use||'—');
    else {
      for (const [url,title] of r.links) {
        if (people.childNodes.length) people.append(', ');
        people.append(anchor(root+url,title));
        if (url.startsWith('people/p-')) people.append(window.GenealogyReader.peek('person',url,title));
      }
    }
    const place=cell('Place');
    if (r.record_place?.[0]) place.append(anchor(root+r.record_place[0],r.record_place[1]));
    else place.append(r.record_place?.[1]||r.tags.area||'—');
    const collection=cell('Source');
    collection.append(r.source?.[1]||r.tags.type||'Other');
    collection.append(node('p',[r.tags.type,r.tags.repository,r.tags.quality,r.tags.status,r.tags.held].filter(Boolean).join(' · '),'meta'));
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
  const chart=node('div',null,'reference-periods');
  const scales=new Map([['sqrt','√ Square root'],['log','Log'],['linear','Linear']]);
  let scale=scales.has(params.get('ref_scale'))?params.get('ref_scale'):'sqrt';
  const dateFilter=filters.get('dated');
  const periods=[], palette=[], zoom=node('div'), note=node('p'), noDate=node('button');
  let zoomKey='', overview=0;
  function bars(first,last,step,include) {
    const strip=node('div',null,'reference-bars');
    strip.setAttribute('role','group');
    strip.setAttribute('aria-label',step===100?'Centuries':step===10?'Decades':'Years');
    for(let start=Math.floor(first/step)*step;start<=last;start+=step){
      if(include&&!include.has(start))continue;
      const from=Math.max(1,start),to=start+step-1;
      const label=step===1?String(from):step===10||step===100?start+'s':from+'–'+to;
      const button=node('button');button.type='button';
      const bar=node('span');bar.setAttribute('aria-hidden','true');
      button.append(bar,node('small',label));
      button.onclick=()=>{
        const reset=button.getAttribute('aria-pressed')==='true';
        if(dateFilter?.value==='Undated')dateFilter.value='';
        low.value=reset?'':from;high.value=reset?'':to;
        refresh();
      };
      periods.push({from,to,label,button,bar,strip});
      strip.append(button);
    }
    return strip;
  }
  function timeline(){
    let first=Infinity,last=-Infinity;
    for(const {year} of rows)if(Number.isFinite(year)){
      first=Math.min(first,year);
      last=Math.max(last,year);
    }
    const head=node('div',null,'reference-scale');
    head.append(node('p','Timeline','eyebrow'));
    for(const [key,text] of scales){
      const button=node('button',text);
      button.type='button';
      button.onclick=()=>{scale=key;refresh();};
      head.append(button);
      palette.push([key,button]);
    }
    const reset=node('button','All years');
    reset.type='button';
    reset.onclick=()=>{
      if(dateFilter)dateFilter.value='';
      low.value=high.value='';
      refresh();
    };
    head.append(reset);
    chart.append(head);
    if(Number.isFinite(first)&&Math.floor(first/100)!==Math.floor(last/100))chart.append(bars(first,last,100));
    chart.append(zoom);
    overview=periods.length;
    const foot=node('div',null,'reference-chart-footer');
    foot.append(note);
    if(dateFilter&&rows.some(r=>r.year==null)){
      noDate.type='button';
      noDate.onclick=()=>{
        dateFilter.value=dateFilter.value==='Undated'?'':'Undated';
        low.value=high.value='';
        refresh();
      };
      foot.append(noDate);
    }
    chart.append(foot);
  }
  function updateChart(eligible,undated){
    const first=+low.value,last=+high.value;
    const counts=new Map();
    for(const {year} of eligible)if(Number.isFinite(year))counts.set(year,(counts.get(year)||0)+1);
    const years=[...counts.keys()].sort((a,b)=>a-b),lo=years[0],hi=years.at(-1);
    const decades=new Set(years.map(y=>Math.floor(y/10)*10));
    const sparse=hi-lo>=24&&(years.length<=8||decades.size<=2);
    // Keep the century strip, then show the selected century's decades or the
    // selected decade's years. Sparse series need no intervening empty bars.
    const detail=first>0&&last>first&&last-first<100;
    const key=detail?[first,last].join(':'):sparse?years.join(','):[lo,hi].join('-');
    if(counts.size&&key!==zoomKey){
      const focused=periods.find(item=>item.button===document.activeElement);
      zoomKey=key;
      periods.length=overview;
      zoom.replaceChildren();
      if(detail)zoom.append(bars(first,last,last-first<24?1:10));
      else if(sparse){
        const shortcuts=bars(lo,hi,10,decades);
        shortcuts.classList.add('reference-shortcuts');
        zoom.append(shortcuts,bars(lo,hi,1,counts));
      }else zoom.append(bars(lo,hi,hi-lo<24?1:10));
      if(focused&&!focused.button.isConnected){
        const current=periods.find(item=>item.from===focused.from&&item.to===focused.to);
        (current?.button||palette.find(([value])=>value===scale)[1]).focus({preventScroll:true});
      }
    }
    const height=scale==='linear'?n=>n:scale==='log'?Math.log1p:Math.sqrt;
    for(const [s,b] of palette)b.setAttribute('aria-pressed',String(s===scale));
    note.textContent='Select a period to filter the list. Bars use a '+scales.get(scale).replace('√ ','').toLowerCase()+' scale.';
    noDate.textContent='Undated · '+undated.toLocaleString();
    noDate.setAttribute('aria-pressed',String(dateFilter?.value==='Undated'));
    if(sparse&&!detail)note.textContent+=' Only years with references are shown.';
    if(counts.size===1)note.textContent='All dated references are from '+lo+'.';
    if(!counts.size)note.textContent=undated?'The matching references have no recorded year.':'No dated references match these filters.';
    const max=new Map();
    for(const item of periods){
      item.total=0;
      for(let y=item.from;y<=item.to;y++)item.total+=counts.get(y)||0;
      max.set(item.strip,Math.max(1,max.get(item.strip)||0,item.total));
    }
    for(const strip of max.keys())strip.hidden=!counts.size;
    for(const {from,to,label,button,bar,total,strip} of periods){
      const pressed=first===from&&last===to;
      button.disabled=!total&&!pressed;
      button.setAttribute('aria-pressed',String(pressed));
      button.title=label+' · '+total.toLocaleString()+(total===1?' reference':' references');
      button.setAttribute('aria-label',button.title);
      bar.style.height=((strip.getAttribute('aria-label')==='Centuries'?34:72)*height(total)/height(max.get(strip)))+'px';
      bar.textContent=total?total.toLocaleString():'';
    }
  }
  function refresh(persist=true) {
    const tokens=fold(q.value).trim().split(/\s+/).filter(Boolean);
    const chosen=choices.filter(([,input])=>input.value);
    const key=(order.value||'date').replace(/^-/,'');
    const dir=order.value.startsWith('-')?-1:1;
    const tallies=new Map(choices.map(([key])=>[key,new Map()]));
    const eligible=[];
    // The timeline, like the date facet itself, offers alternatives even when
    // the reader has narrowed the results to undated records.
    const datedAlternatives=dateFilter?.value==='Undated'?[]:null;
    for(const row of rows){
      if (!shared(row)||!tokens.every(t=>searchable(row).includes(t))) continue;
      if(record?.value && record.value!==row.record_id && record.value!==row.url)continue;
      const miss=chosen.filter(([k,input])=>facet(row,k)!==input.value);
      if (!miss.length)eligible.push(row);
      if(miss.length===1 && miss[0][0]==='dated')datedAlternatives?.push(row);
      if(miss.length>1)continue;
      for (const [key,tally] of tallies) {
        if(miss.length&&miss[0][0]!==key)continue;
        const v=facet(row,key);
        if (v)tally.set(v,(tally.get(v)||0)+1);
      }
    }
    for(const [k,input] of choices){
      for(const option of input.options)if(option.value){
        const label=option.value+' ('+(tallies.get(k).get(option.value)||0).toLocaleString()+')';
        if(option.textContent!==label)option.textContent=label;
      }
    }
    showFilters();
    if(!other){
      updateChart(datedAlternatives||eligible,tallies.get('dated')?.get('Undated')||0);
      for(const [a,path,prefix] of [[records,'records.html',''],[all,'sources.html','ref_']]){
        const query=new URLSearchParams();
        const common=prefix?filters:[['q',q],['from',low],['to',high]];
        for(const [k,input] of common)if(input.value)query.set(prefix+k,input.value);
        a.setAttribute('href',root+path+(query.size?'?'+query:''));
      }
    }
    const exact=low.value&&low.value===high.value?Number(low.value):null;
    found=eligible.filter(r=>(!low.value&&!high.value)||r.other_years?.includes(exact)||(Number.isFinite(r.year)&&
      (!low.value||r.year>=+low.value)&&(!high.value||r.year<=+high.value)));
    const word=r=>key==='name'?r.title:key==='people'?r.sort_name||r.links?.[0]?.[1]||'':
      key==='place'?r.record_place?.[1]||r.tags.area||'':r.source?.[1]||r.tags.type||'';
    const byYear=(a,b,direction=1)=>Number(!a.year)-Number(!b.year)||direction*((a.year||0)-(b.year||0));
    if (order.value) found.sort((a,b)=>{
      if (key==='date') return byYear(a,b,dir);
      const x=word(a),y=word(b);
      return Number(!x)-Number(!y)||dir*x.localeCompare(y)||byYear(a,b);
    });
    for (const [name,th] of sorters) {
      if (name===key) th.setAttribute('aria-sort',dir===1?'ascending':'descending');
      else th.removeAttribute('aria-sort');
    }
    if (persist) {
      const state=Object.fromEntries([...filters.values()].map(n=>[n.name,n.value]));
      if (!other) {
        for (const key of aliases) state[key]='';
        state.ref_scale=scale==='sqrt'?'':scale;
      }
      saveQuery(state);
    }
    limit=size;draw();
  }
  controls.onsubmit=e=>e.preventDefault();
  controls.onreset=e=>{e.preventDefault();scale='sqrt';for (const input of filters.values()) input.value='';refresh();q.focus();};
  more.onclick=()=>{
    const start=limit;limit+=other?20:size;draw(start);
    const target=other?compact.children[start]:body.rows[start];
    target?.querySelector('a')?.focus();
  };
  save.onclick=()=>download('references.json',JSON.stringify(found.map(({title,detail,url,tags,year,dates,other_years,links,record_id,record_place,source})=>
    ({title,detail,url,tags,year,dates,other_years,links,record_id,record_place,source})),null,2)+'\n');
  if(other){
    const details=node('details'),summary=node('summary','Refine or export these references');
    details.open=!document.querySelector('[data-records-filters]')||[...filters.values()].some(input=>input.value);
    details.append(summary,controls,active,wrap);
    box.append(compact,status,more,details);
  }else {
    timeline();
    if(!group)all.remove();
    const details=node('details',null,'reference-filters');
    details.open=true;
    const main=node('div',null,'reader-filters reference-query');
    main.append(q.parentElement,order.parentElement,clear);
    const facets=node('div',null,'reader-filters reference-facets');
    facets.append(...controls.children);
    details.append(filterTitle,facets);
    controls.classList.remove('reader-filters');
    controls.append(main,cross,details);
    box.append(chart,controls,active,status,wrap,more);
  }
  if(pending){
    window.GenealogyReader.filterReferences(...pending);
    pending=null;
  }else refresh(false);
  if(record?.value&&location.hash==='#source-list')body.rows[0]?.scrollIntoView({block:'start'});
})();

/* Search the complete public collection even when the HTML is split across pages. */
(async () => {
  'use strict';
  const box = document.querySelector('[data-directory]');
  if(!box)return;
  const {node, anchor, peek, fold, download, storage, saveQuery:writeQuery, pager, field, select, loadScript} = window.GenealogyReader;
  const embedded=box.closest('[data-catalogue-queue]');
  const prefix=embedded?'rq-':'';
  const params=new URLSearchParams();
  for(const [key,value] of new URLSearchParams(location.search)){
    if(key.startsWith(prefix))params.append(key.slice(prefix.length),value);
  }
  const view=box.dataset.directory;
  const fragmentPrefix=view==='library'?'collection-':view==='transcriptions'?'court-':'';
  const isCollection=()=>fragmentPrefix&&location.hash.startsWith('#'+fragmentPrefix);
  const saveQuery=values=>writeQuery(Object.fromEntries(Object.entries(values).map(([key,v])=>[prefix+key,v])),isCollection());
  let data=view==='queue'?window.GENEALOGY_QUEUE:window.GENEALOGY_DIRECTORY;
  const queueRows=queue=>{
    const tag=(rows,closure,closed)=>rows.map(r=>({...r,closed,tags:{...r.tags,closure}}));
    return [...tag(queue.rows,'Open actions',false),...tag(queue.closed||[],'Closed decisions',true)];
  };
  const proposals=document.querySelector('#wikitree-new-profiles details');
  if(proposals){
    const show=()=>{if(location.hash==='#wikitree-new-profiles')proposals.open=true;};
    window.addEventListener('hashchange',show);
    show();
  }
  if(embedded){
    const openQueue=()=>{
      if(!['#research-queue','#wikitree-new-profiles'].includes(location.hash)) return;
      if(location.hash==='#wikitree-new-profiles' && document.getElementById('wikitree-new-profiles'))return;
      embedded.open=true;
      if(location.hash!=='#research-queue')embedded.scrollIntoView({block:'start'});
    };
    window.addEventListener('hashchange',openQueue);
    openQueue();
    if(params.size)embedded.open=true;
    if(!embedded.open)await new Promise(resolve=>{
      function reveal(){
        if(!embedded.open)return;
        embedded.removeEventListener('toggle',reveal);
        resolve();
      }
      embedded.addEventListener('toggle',reveal);
    });
    box.setAttribute('aria-busy','true');
    try{
      data=await loadScript('data/queue-directory','GENEALOGY_QUEUE',v=>Array.isArray(v?.rows));
    }catch{
      box.append(node('p','The interactive queue could not be loaded. '),anchor('queue.html','Open the full queue'));
      return;
    }finally{box.removeAttribute('aria-busy');}
  }
  if (data && view==='queue') {
    window.GENEALOGY_DIRECTORY=data;
    data={...data,facets:{...data.facets,closure:'Open or closed'},rows:queueRows(data)};
  }
  if (data && view==='profile-matches') {
    const queue=window.GENEALOGY_QUEUE;
    const reviews=queue?queueRows(queue).filter(r=>r.tags.profiles):[];
    const profiles=data.rows.map(r=>({...r,tags:{...r.tags,kind:'Profile identity',closure:'Profile inventory'}}));
    const work=reviews.map(r=>({...r,tags:{
      kind:r.tags.kind,status:r.tags.status,match:r.tags.profiles,closure:r.tags.closure
    }}));
    data={...data,facets:{kind:'Work',status:'Status',...data.facets,closure:'Open or closed'},rows:[...profiles,...work]};
  }
  if (!data?.rows?.length) return;
  const jumps=document.querySelector('[data-finding-jumps]');
  if (jumps && data.rows.length>jumps.childElementCount) {
    const section=jumps.closest('details');
    const populate=()=>{
      if (!section.open) return;
      const list=document.createDocumentFragment();
      for (const row of data.rows.slice(jumps.childElementCount)) {
        const item=node('li');
        item.append(anchor(row.url,row.title));
        list.append(item);
      }
      jumps.append(list);
      section.removeEventListener('toggle',populate);
    };
    section.addEventListener('toggle',populate);
    populate();
  }
  const register = view==='queue'||view==='profile-matches';
  if (register && !embedded) {
    const disclosure = node('details', null, 'rq-disclosure');
    const inventory = data.rows.filter(r=>r.tags.closure==='Profile inventory').length;
    const closed = data.rows.filter(r=>r.closed).length;
    const total = data.rows.length;
    const counts = [total.toLocaleString()+(total===1?' register entry':' register entries')];
    if (inventory) counts.push(inventory.toLocaleString()+' profiles');
    counts.push((total-inventory-closed).toLocaleString()+' open',closed.toLocaleString()+' closed');
    disclosure.open=true;
    disclosure.id='research-queue';
    box.before(disclosure);
    disclosure.append(node('summary',counts.join(' · ')),box);
  }
  const results = box.querySelector('.reader-list');
  const summary = node('p', '', 'reader-count');
  summary.setAttribute('role', 'status');
  const controls = node('form', '', 'reader-filters');
  controls.setAttribute('role', 'search');
  controls.setAttribute('aria-label',embedded?'Filter the research queue':'Filter this collection');
  const selection = view==='events' ? await window.GenealogyReader.readSelection() : null;
  const fields = new Map();
  function add(key, label, input) {
    input.name = prefix+key;
    if(embedded)input.id=input.name;
    fields.set(key, input);
    controls.append(field(label, input));
    return input;
  }
  const candidates = view === 'candidate-matches';
  if (candidates) data.facets.sex ||= 'Recorded sex';
  const chronology=view==='events';
  const earlyPeriods = new Map();
  if (view==='early-records') {
    for (const [id,first,last,label] of [
      ['all',0,1650,'All entries through 1650'], ['1450-1600',1450,1600,'1450–1600'],
      ['0-1449',0,1449,'Before 1450'], ['1601-1650',1601,1650,'1601–1650']
    ]) {
      if (params.get('era')===id || data.rows.some(r=>r.year>=first && r.year<=last)) {
        earlyPeriods.set(id,{first,last,label});
      }
    }
    // Retain custom range links and let explicit year bounds override a preset.
    const era = params.get('era');
    if (era==='all' || /^\d{1,4}-\d{1,4}$/.test(era)) {
      if (!earlyPeriods.has(era) || params.has('from') || params.has('to')) {
        const [first,last] = era==='all' ? ['0','1650'] : era.split('-');
        if (!params.has('from') && +first) params.set('from',first);
        if (!params.has('to')) params.set('to',last);
        params.delete('era');
      }
    }
  }
  const references=view==='references';
  const eventModes=[
    ['life','Life events','Personal events'],['mention','Record mentions','Records mentioning people'],
    ['family','Family evidence','Wider family evidence'],['unresolved','Dates needing review','Dates needing review'],
    ['research','Later research & DNA','Later research & DNA']
  ];
  const search = add('q', chronology?'Search the chronology':'Search', node('input'));
  search.type = 'search';
  search.placeholder = embedded?'Person, place, profile or question':'Name, place or words';
  for (const [key, label] of Object.entries(data.facets)) {
    if (chronology && key==='mode') {
      const menu=add(key,'Show',select([...eventModes.map(([,value,title])=>[value,title]),['','All entries']]));
      // Keep existing selection links inclusive. The unfiltered chronology
      // opens on personal events when this edition has them.
      const alias=eventModes.find(([id])=>id===params.get('mode'));
      const filtered=selection?.members || selection?.place || [...params.keys()].length;
      if (alias) params.set(key,alias[1]);
      else if (params.get(key)==='all') params.set(key,'');
      menu.value=!filtered && data.rows.some(row=>row.tags.mode==='Life events')?'Life events':'';
      continue;
    }
    const unique = [...new Set(data.rows.map(r => r.tags?.[key]).filter(Boolean))];
    if (candidates && key==='role') {
      for (const role of ['Father','Mother']) if (!unique.includes(role)) unique.push(role);
    }
    if (candidates && key==='sex' && !unique.includes('Male')) unique.push('Male');
    unique.sort((a,b) => a.localeCompare(b, undefined, {numeric: true}));
    const groups = view==='review' && key==='kind' ? [
      ['', 'All review items'], ['Maintained conclusion','Maintained conclusions'], ['Date/role conflict','Date and role conflicts']
    ] : [['','All']];
    if (key==='era') {
      for (const [id,period] of earlyPeriods) groups.push([id,period.label]);
    }
    add(key, label, select([...groups, ...unique.map(v => [v, v])]));
  }
  if (data.years) {
    for (const [key, label] of [['from', 'From year'], ['to', 'To year']]) {
      const input = add(key, label, node('input'));
      input.type = 'number';
      input.min = '1';
      input.max = '9999';
    }
  }
  let candidateOnly, maleOnly;
  const automatic = candidates && data.rows.some(r => Number.isFinite(r.score));
  if (candidates) {
    const local = add('location', 'Place in either profile', node('input'));
    local.type = 'search';
    local.placeholder = 'Town, parish or county';
    candidateOnly=node('input'); candidateOnly.type='checkbox';
    maleOnly=node('input'); maleOnly.type='checkbox';
    if (params.has('candidateLocation')) {
      params.set('location',params.get('candidateLocation'));
      candidateOnly.checked=true;
    }
    if (automatic) {
      const score = add('score', 'Minimum search priority (0–100)', node('input'));
      score.type='number';score.min='0';score.max='100';score.defaultValue='40';
    }
  }
  const scored = data.rows.some(r => Number.isFinite(r.estimate));
  if (scored) {
    const input = add('minimum', 'Minimum estimate (%)', node('input'));
    input.type = 'number'; input.min = '1'; input.max = '99';
  }
  const orderLabel=view==='notables'?'Featured biographies':view==='library'?'Featured studies':'Collection order';
  if (['transcriptions','source-copies'].includes(view))
    add('display','Show',select([['',view==='source-copies'?'By access route':'Collections'],['list','List']]));
  if (view==='transcriptions') {
    const people=new Map();
    for (const row of data.rows) for (const [id,name] of row.people||[]) people.set(id,name);
    if (people.size) add('person','Linked person',select([['','Everyone'],...[...people].sort((a,b)=>a[1].localeCompare(b[1]))]));
  }
  add('order', 'Order', select([['', orderLabel], ['title', 'A–Z'], ['reverse', 'Z–A'],
    ...(scored ? [['estimate', 'Highest estimate']] : []),
    ...(automatic ? [['score', 'Highest search priority']] : []),
    ...(data.years ? [['year', 'Earliest first'], ['newest', 'Latest first']] : [])]));
  if (data.review) add('draft', 'Local decision', select([
    ['', 'All items'], ['staged', 'Staged in this browser'], ['pending', 'Still to review']
  ]));
  const reset = node('button', 'Reset');
  reset.type = 'reset';
  controls.append(reset);
  const exportRows = node('button', box.dataset.directory === 'source-copies' ?
    'Download enquiry list' : 'Export matching entries');
  exportRows.type = 'button';
  if (!data.review || view === 'queue') controls.append(exportRows);
  const nav = pager('Result pages', next => {page = next; render(true); summary.focus();});
  const browse=results.classList.contains('browse-list');
  const numbers=box.querySelector('.browse-pages');
  function numberLinks(count) {
    if (!numbers) return;
    numbers.hidden=count<2;
    numbers.replaceChildren();
    let previous=-1;
    for(let i=0;i<count;i++) {
      if(count>100 && i!==0 && i!==count-1 && Math.abs(i-page)>4)continue;
      if(i>previous+1)numbers.append('…');
      if(i===page){
        const current=node('strong',String(i+1));
        current.setAttribute('aria-current','page');numbers.append(current);
      }else{
        const url=new URL(location.href);
        if (i) url.searchParams.set('page',i+1);else url.searchParams.delete('page');
        const a=anchor(url.href,String(i+1));
        a.onclick=e=>{
          if(e.ctrlKey||e.shiftKey||e.altKey||e.metaKey||e.button)return;
          e.preventDefault();page=i;render(true);summary.focus();
        };
        numbers.append(a);
      }
      previous=i;
    }
  }
  summary.tabIndex = -1;
  const sourceRecords = view==='source-records';
  const selectionKey = sourceRecords ? (params.get('record')?'record':'source') : 'item';
  let selected = data.review||sourceRecords ? params.get(selectionKey)||'' : '';
  const selectionId = row => sourceRecords ?
    (selectionKey==='record' ? row.record_id : row.source?.[0]) : row.key;
  const focusBar = node('div',null,'reader-links');
  const release = node('button','Show all items');
  release.onclick = () => {
    selected=''; page=0; render(true); summary.focus();
  };
  const focusText=sourceRecords ? (selectionKey==='record'?'Showing one catalogue entry.':'Showing entries from one source.') :
    'Opened from an individual item.';
  focusBar.append(node('p',focusText),release);
  if (selected) box.before(focusBar);
  const aliases = view === 'candidate-matches'
    ? {maxYear:'to', max_year:'to', minScore:automatic?'score':'minimum', min_score:automatic?'score':'minimum', parentRole:'role', parent_role:'role'}
    : view === 'events' ? {country:'region'} : view === 'queue' ? {match:'profiles'} : view==='transcriptions' ? {repository:'collection'} : {};
  for (const [old, current] of Object.entries(aliases)) {
    if (params.has(old) && !params.has(current)) params.set(current, params.get(old));
  }
  if (view === 'candidate-matches' && !params.has('sex') && /^(1|true|yes)$/i.test(params.get('malesOnly')||params.get('males_only'))) {
    params.set('sex', 'Male');
  }
  if (view==='queue'||view==='profile-matches') {
    const aliasesByField={
      kind:{'research question':'Question','wikitree amendment':'Amendment'},
      closure:{closed:'Closed decisions',open:'Open actions','closed identity reviews':'Closed decisions'},
      review:{reviewed:'complete','needs review':'pending'},
      status:{'open question':'Open','draft review':'Draft'},
      [view==='queue'?'profiles':'match']:{'already linked':'All named people linked','partly matched':'Some people linked'}
    };
    for (const [key,options] of Object.entries(aliasesByField)) {
      const value=fold(params.get(key)).replace(/[_-]/g,' ');
      if(Object.hasOwn(options,value))params.set(key,options[value]);
    }
  }
  if (view === 'queue' && !params.has('draft') && ['pending','complete'].includes(params.get('review'))) {
    params.set('draft', params.get('review') === 'complete' ? 'staged' : 'pending');
  }
  if(view==='library'&&!params.has('kind'))params.set('kind',params.get('topic')||params.get('category')||'');
  if (params.get('sort')==='name'&&!params.has('order')) params.set('order','title');
  for (const [key, input] of fields) {
    if (params.has(key)) input.value = params.get(key);
    if (input.tagName === 'SELECT' && input.selectedIndex < 0) {
      const keyMatch = fold(params.get(key)).replace(/[_-]/g, ' ');
      input.selectedIndex = Math.max(0, [...input.options].findIndex(o => fold(o.value) === keyMatch));
    }
  }
  let page = Math.max(0, (Number.parseInt(params.get('page'), 10) || 1) - 1);
  const rows = data.rows.map(entry => ({...entry, search: fold([entry.title, entry.detail, entry.year,
    ...Object.values(entry.tags || {}), entry.terms, entry.clue?.[1], entry.caution?.[1], ...(entry.links || []).map(l => l[1])].join(' '))}));

  let libraryList=false,showCollections,showList,refine;
  const libraryHeading=document.querySelector('.library-heading');
  const libraryIcons=libraryHeading?.querySelector('template')?.content;
  const topicIcons=new Map();
  if(view==='library'){
    libraryList=params.get('display')==='list'||params.get('view')==='all'||
      (page>0&&params.get('display')!=='collections')||[...fields.values()].some(input=>input.value);
    const modes=node('div',null,'library-modes');
    modes.setAttribute('role','group');modes.setAttribute('aria-label','Study display');
    showCollections=node('button','Collections');
    showList=node('button','Study list');
    showCollections.type=showList.type='button';
    const overview=()=>{libraryList=false;controls.reset();};
    showCollections.onclick=()=>{overview();showCollections.focus();};
    showList.onclick=()=>{libraryList=true;page=0;render(true);};
    modes.append(showCollections,showList);
    const bar=node('div',null,'library-bar'),label=search.parentElement;
    search.setAttribute('aria-label','Search studies');
    search.placeholder='Search studies by name, place or subject';
    label.firstChild.remove();
    if(libraryIcons)label.prepend(libraryIcons.firstElementChild.cloneNode(true));
    bar.append(label,modes);
    refine=node('div',null,'library-refine');
    refine.append(...controls.children);
    controls.append(bar,refine);
    document.querySelector('.library-hero a[href="#research-studies"]')?.addEventListener('click',overview);
    for(const a of document.querySelectorAll('.library-topics [data-topic]')){
      topicIcons.set(a.dataset.topic,a.querySelector('svg'));
      a.addEventListener('click',e=>{
        if(e.button||e.altKey||e.shiftKey||e.ctrlKey||e.metaKey)return;
        e.preventDefault();openCollection(a.dataset.topic);
      });
    }
    const reveal=()=>{
      if(location.hash==='#edition-updates'){
        const updates=document.getElementById('edition-updates');
        if(updates)updates.open=true;
      }
    };
    reveal();window.addEventListener('hashchange',reveal);
  }

  // Collection links also work when the group starts beyond the first page.
  // Resolve older abbreviated names only if they identify one collection.
  const collectionIds=new Map(),starts=new Map();
  if(fragmentPrefix){
    const used=new Set();
    for(const [i,row] of rows.entries()){
      const topic=view==='library'?row.tags.kind||'Study':row.tags.collection;
      if(!topic||collectionIds.has(topic))continue;
      const slug=fold(topic).replace(/[^\p{L}\p{N}]+/gu,'-').replace(/^-|-$/g,'')||'other';
      const key=fragmentPrefix+slug;
      let id=key,n=1;
      while(used.has(id))id=key+'-'+(++n);
      used.add(id);
      starts.set(id,view==='library'?collectionIds.size:i);
      collectionIds.set(topic,id);
    }
  }
  function collectionHeading(card,heading,title){
    const id=collectionIds.get(title);
    if(!id)return;
    card.id=id;
    const permalink=anchor('#'+id,'#');
    permalink.className='collection-permalink';
    permalink.setAttribute('aria-label','Link to '+title);
    const line=node('div',null,'collection-link');
    heading.replaceWith(line);
    line.append(heading,permalink);
  }
  function revealCollection(){
    if(!isCollection())return false;
    let key;
    try {key=decodeURIComponent(location.hash.slice(1));}catch(_){return false;}
    if(!starts.has(key)){
      const choices=[...starts.keys()].filter(id=>id.startsWith(key+'-'));
      if(choices.length!==1)return false;
      key=choices[0];
    }
    libraryList=false;
    fields.forEach(input=>{input.value='';});
    page=Math.floor(starts.get(key)/data.size);
    render(false);
    writeQuery({...Object.fromEntries([...fields.keys(),...Object.keys(aliases)].map(k=>[k,''])),
      topic:'',category:'',view:'',sort:'',display:'',page:''});
    document.getElementById(key)?.scrollIntoView({block:'start'});
    return true;
  }

  function openCollection(kind){
    fields.forEach(input=>{input.value='';});
    fields.get('kind').value=kind;
    libraryList=true;page=0;render(true);
    document.getElementById('research-studies')?.focus();
  }

  function collections(found){
    const groups=new Map();
    for(const study of found){
      const topic=study.tags.kind||'Study';
      if(!groups.has(topic))groups.set(topic,[]);
      groups.get(topic).push(study);
    }
    const total=Math.ceil(groups.size/data.size);
    page=Math.min(page,Math.max(0,total-1));
    nav.update(page,total);
    const start=page*data.size;
    results.replaceChildren(...[...groups].slice(start,start+data.size).map(([topic,group])=>{
      const card=node('li',null,'directory-section'),head=node('div',null,'collection-heading');
      const word=group.length===1?'study':'studies';
      const heading=node('h3',topic);
      const icon=topicIcons.get(topic)||libraryIcons?.lastElementChild;
      if(icon)head.append(icon.cloneNode(true));
      const count=node('span');
      count.append(node('strong',group.length.toLocaleString()),' '+word);
      head.append(heading,count);
      collectionHeading(card,heading,topic);
      const primary=group[0],body=node('div',null,'collection-body');
      body.append(node('p','Principal study','eyebrow'),anchor(primary.url,primary.title));
      if(primary.detail)body.append(node('p',primary.detail));
      const more=node('ul');
      for(const study of group.slice(1,4)){
        const li=node('li');li.append(anchor(study.url,study.title));more.append(li);
      }
      if(more.childElementCount)body.append(more);
      const browse=node('button','Browse '+group.length.toLocaleString()+' '+word+' →');
      browse.type='button';browse.setAttribute('aria-label',browse.textContent+' · '+topic);
      browse.onclick=()=>openCollection(topic);body.append(browse);
      card.append(head,body);return card;
    }));
    summary.textContent=(groups.size===1?'1 collection':groups.size.toLocaleString()+' collections')+
      ' · '+(found.length===1?'1 study':found.length.toLocaleString()+' studies');
  }

  // Private annotations are local to this published site, separate from the research database.
  const drafts = new Map();
  const draftKey = 'decisions';
  const stageBar = node('div', '', 'review-actions');
  const info = node('span');
  info.setAttribute('role', 'status');
  const exportButton = node('button', 'Export staged decisions');
  exportButton.type = 'button';
  function updateStage(message = '') {
    exportButton.disabled = drafts.size === 0;
    info.textContent = `${drafts.size} staged decision${drafts.size === 1 ? '' : 's'}. ${message}`;
  }
  function persist(key) {
    // The queue and full review share a store. Update only this item, including
    // when a second tab has staged a decision since this page was opened.
    const saved = storage.get(draftKey, {});
    const decisions = saved && typeof saved === 'object' && !Array.isArray(saved) ? saved : {};
    if (drafts.has(key)) decisions[key] = drafts.get(key);
    else delete decisions[key];
    const written = storage.set(draftKey, decisions);
    updateStage(written ? 'Saved in this browser.' : 'Browser storage is unavailable. Export before leaving.');
  }
  if (data.review) {
    const saved = storage.get(draftKey, {});
    for (const row of rows) {
      if (row.closed) continue;
      const value = saved?.[row.key];
      if (value && typeof value.summary === 'string' && typeof value.source === 'string') drafts.set(row.key, value);
    }
    exportButton.addEventListener('click', () => {
      const decisions = rows.filter(r => drafts.has(r.key)).map(r => {
        const {summary, source, confidence, next, rationale, changes, confirmed, review_context} = drafts.get(r.key);
        return {review_item: r.key, record_id: r.record_id, title: r.title, url: r.url, kind: r.tags.kind,
                current_status: r.tags.status, summary, source, confidence, next, rationale, changes,
                confirmed:confirmed===true, review_context};
      });
      download('staged-decisions.json', JSON.stringify(decisions, null, 2) + '\n');
    });
    stageBar.append(info, exportButton);
    updateStage();
    box.before(stageBar);
  }
  function editor(row) {
    const details = node('details', '', 'review-editor');
    const legend = node('summary');
    const form = node('form');
    const inputs = {};
    for (const [key, label, required] of [['summary', 'Decision summary', true], ['source', 'Source and locator', true],
                                         ['confidence', 'Confidence', true], ['rationale','Rationale or source passage',false],
                                         ['next', 'Next check', false]]) {
      const input = key === 'confidence' ? select([['', 'Choose an assessment'], ...[
        'Documented', 'Probable', 'Possible', 'Disproved', 'Unassessed'
      ].map(v => [v, v])]) : node('textarea');
      input.required = required;
      input.name = key;
      if (input.tagName === 'TEXTAREA') {input.maxLength = 4000; input.rows = 3;}
      input.addEventListener('input', () => input.setCustomValidity(''));
      inputs[key] = input;
      form.append(field(label, input));
    }
    const basis = row.review_context;
    const changes = node('textarea'), confirm = node('input'), warning = node('p',null,'review-warning');
    changes.name = 'changes'; changes.rows = 4; changes.maxLength = 20000; changes.spellcheck = false;
    changes.addEventListener('input',()=>changes.setCustomValidity(''));
    confirm.type = 'checkbox'; confirm.name = 'confirmed';
    confirm.onchange = () => { changes.setCustomValidity(''); inputs.rationale.setCustomValidity(''); };
    if (basis) {
      const options = Object.keys(basis.fields);
      const edits = node('fieldset',null,'review-fields');
      const templates = node('div',null,'review-templates');
      const help = node('p','Optional. Choose a field to insert its current value. Edit the value inside the quotation marks.','meta');
      if (basis.type==='event')
        help.append(' Enter an exact date as YYYY, YYYY-MM or YYYY-MM-DD. A place needs its public place ID.');
      if (basis.type==='relationship')
        help.append(' A new assessment leaves the previous grade and estimate in the assessment history.');
      for (const key of options) {
        const button = node('button','Edit '+key.replaceAll('_',' '));
        button.type='button';
        button.onclick=()=>{
          let obj;
          try { obj=changes.value.trim()?JSON.parse(changes.value):{}; } catch { obj=null; }
          if (!obj||Array.isArray(obj)||typeof obj!=='object') {
            changes.setCustomValidity('Enter a JSON object before adding another field.'); changes.reportValidity(); return;
          }
          if (!Object.hasOwn(obj,key)) obj[key]=key==='confidence' && inputs.confidence.value ?
            level(inputs.confidence.value) : basis.fields[key];
          changes.value=JSON.stringify(obj,null,2);
          changes.dispatchEvent(new Event('input',{bubbles:true}));
          changes.focus();
        };
        templates.append(button);
      }
      const include=node('label',null,'review-include');
      include.append(confirm,'Include this edit in the change proposal');
      edits.append(node('legend','Proposed field changes'),help,templates,field('Structured changes (JSON)',changes),include);
      form.append(edits);
    }
    function level(name) {
      return name==='Unassessed'?'unknown':name.toLowerCase();
    }
    function readChanges(){
      if(!changes.value.trim()&&!confirm.checked)return {};
      let obj;
      try { obj=JSON.parse(changes.value); } catch { obj=null; }
      if (!obj||typeof obj!=='object'||Array.isArray(obj)||!Object.keys(obj).length)
        throw Error('Enter a non-empty JSON object with a proposed field change.');
      for(const [key,value] of Object.entries(obj)){
        if(!Object.hasOwn(basis.fields,key))throw Error('Choose a field listed above.');
        if(typeof value!=='string'||!value.trim()||value.length>4000)throw Error('Each new value needs 1 to 4,000 characters.');
        if(value.trim()===basis.fields[key])throw Error('Change the existing value or remove the field.');
        if (key==='date') {
          const date = value.trim();
          if (!/^[1-9]\d{3}(?:-(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|[12]\d|3[01]))?)?$/.test(date) ||
              (date.length===10 && new Date(date).toISOString().slice(0,10)!==date))
            throw Error('Enter a valid date as YYYY, YYYY-MM or YYYY-MM-DD.');
        }
        if(key==='confidence'&&level(inputs.confidence.value)!==value.trim())
          throw Error('Use the selected confidence in the changes. Write unassessed as “unknown”.');
      }
      return obj;
    }
    inputs.confidence.addEventListener('change',()=>changes.setCustomValidity(''));
    inputs.rationale.addEventListener('input',()=>inputs.rationale.setCustomValidity(''));
    changes.addEventListener('input',()=>inputs.rationale.setCustomValidity(''));
    form.prepend(warning);
    const preview = node('output', '', 'decision-preview');
    const updateDraft = () => {
      preview.hidden = !inputs.summary.value.trim();
      preview.textContent = [row.title, inputs.summary.value.trim(), inputs.source.value.trim(),
        inputs.confidence.value, inputs.next.value.trim()].filter(Boolean).join('\n');
    };
    form.addEventListener('input', updateDraft);
    const submit = node('button', 'Stage decision');
    const remove = node('button', 'Remove decision');
    remove.type = 'button';
    function fill() {
      const value = drafts.get(row.key);
      legend.textContent = value ? 'Staged locally · edit decision' : 'Stage a sourced decision';
      for (const [key, input] of Object.entries(inputs)) input.value = value?.[key] || '';
      const stale = value?.review_context && value.review_context.version!==basis?.version;
      warning.hidden = !stale;
      warning.textContent = stale?'The record has changed since you staged this decision. Check the new values before saving again.':'';
      changes.value = value?.changes && Object.keys(value.changes).length ? JSON.stringify(value.changes,null,2) : '';
      confirm.checked = !stale && value?.confirmed===true;
      changes.setCustomValidity('');
      for (const input of Object.values(inputs)) input.setCustomValidity('');
      remove.hidden = !value;
      updateDraft();
    }
    form.addEventListener('submit', event => {
      event.preventDefault();
      for (const input of Object.values(inputs)) {
        if (input.required && !input.value.trim()) {
          input.setCustomValidity('Enter a value.'); input.reportValidity(); return;
        }
      }
      let proposed;
      try{proposed=readChanges();}
      catch(error){changes.setCustomValidity(error.message);changes.reportValidity();return;}
      if(confirm.checked&&!inputs.rationale.value.trim()){
        inputs.rationale.setCustomValidity('Give a reason for the proposed change.');inputs.rationale.reportValidity();return;
      }
      const values=Object.fromEntries(Object.entries(inputs).map(([k,v])=>[k,v.value.trim()]));
      drafts.set(row.key,{...values,changes:proposed,confirmed:confirm.checked,review_context:basis});
      persist(row.key); fill(); details.open = false;
      if (fields.get('draft').value === 'pending') { render(false); summary.focus(); }
      else legend.focus();
    });
    remove.addEventListener('click', () => {
      drafts.delete(row.key); persist(row.key); fill(); details.open = false;
      if (fields.get('draft').value === 'staged') { render(false); summary.focus(); }
      else legend.focus();
    });
    form.append(preview, submit, remove);
    details.append(legend, form);
    fill();
    return details;
  }
  const viewer = document.querySelector('[data-document-viewer]');
  function reviewed(row, li) {
    const columns=node('div',null,'review-columns');
    const before=node('div'), issue=node('div');
    before.append(node('h3','Recorded value'));
    const facts=node('dl');
    const context=row.review_context;
    for(const [key,value] of Object.entries({...context.fields,...context.original})){
      const title=key.replaceAll('_',' ');
      facts.append(node('dt',title[0].toUpperCase()+title.slice(1)),
        node('dd',Array.isArray(value)?value.join(' · '):key==='estimate'?value+'%':value||'Not recorded'));
    }
    before.append(facts);
    issue.append(node('h3','Current conclusion or question'));
    if (row.detail) issue.append(node('p',row.detail));
    else issue.append(node('p',row.tags.status));
    for(const [title,clue] of [['Evidence',row.clue],['Caution',row.caution]]){
      if(!clue)continue;
      const p=node('p'); p.append(node('strong',title+' '),anchor(clue[0],clue[1])); issue.append(p);
    }
    columns.append(before,issue);
    li.append(columns);
  }
  function item(row,level=2) {
    const li = node('li');
    if (row.portrait) {
      const [href,caption,source]=row.portrait;
      const figure=node('figure',null,'notable-portrait'),image=node('img'),link=anchor(href,'');
      image.alt=caption;image.loading='lazy';image.src=href;link.append(image);
      const credit=node('figcaption',caption+' · ');
      credit.append(anchor(source,'Image source'));figure.append(link,credit);li.append(figure);
    }
    const year=row.dates||row.year;
    const tags = [year, ...Object.values(row.tags || {})].filter(Boolean);
    const indexed=chronology||references;
    const content=indexed?node('div'):li;
    if (indexed) {
      li.className='dated-entry';
      const date=node('div',year||'Undated');
      const area=references?row.tags?.area:row.tags?.region;
      if (area) date.append(node('small',area));
      li.append(date,content);
      if (row.tags?.type) content.append(node('p',row.tags.type,'eyebrow'));
      const status=references?row.tags?.held:row.tags?.mode;
      if (status) li.append(node('span',status,'entry-status'));
    } else if (tags.length) li.append(node('p', tags.join(' · '), 'eyebrow'));
    const title = node('h'+level);
    title.append(anchor(row.url, row.title));
    if (view==='person-index'||view==='notables') title.append(peek('person',row.url,row.title));
    content.append(title);
    if(view==='review'&&row.review_context)reviewed(row,li);
    else if (row.detail && (!chronology || row.detail!==String(year))) content.append(node('p',row.detail));
    if (row.links?.length) {
      const related = node(view==='notables'?'ul':'p', '', 'meta');
      row.links.forEach(([url, label], i) => {
        if(view==='notables'){
          const link=node('li');
          link.append(anchor(url,label));related.append(link);return;
        }
        if (i) related.append(' · ');
        related.append(anchor(url, label));
        if (view==='events'&&url.startsWith('people/p-')) related.append(peek('person',url,label));
      });
      if(view==='notables'){
        const more=node('details');
        more.append(node('summary','Sources & evidence'),related);
        li.append(more);
      }else content.append(related);
    }
    if (view==='events') {
      const source=row.tags.mode==='Record mentions';
      content.append(source ? peek('record',row.url,row.title,'Source & detail') : peek('evidence',row,row.title,'Inspect the assertion'));
    }
    if (data.review&&!row.closed) li.append(editor(row));
    if (viewer && row.tags.kind === 'Image') {
      const button = node('button', 'Preview image');
      button.setAttribute('aria-label', 'Preview image · ' + row.title);
      button.onclick = () => window.GenealogyReader.preview(viewer, row, button);
      li.append(button);
    }
    return li;
  }
  // Plain HTML has the same rows as a paginated list. Align the comparable
  // fields in columns when the local index is available.
  const columns = register ? ['Person or study','Status','Work type','Profile match','Assessment and evidence'] :
    candidates ? ['Rank','Profile needing a parent','Potential parent',automatic?'Score or estimate':'Estimate','Strongest clue','Main caution'] :
    view === 'relationship-audit' ? ['Review date','Person','Relationship','Earlier → new grade','Evidence and scope'] : null;
  const table = node('table', null, register ? 'research-table queue-table' : 'research-table');
  if (columns) {
    const region = node('div', null, 'table-wrap');
    table.setAttribute('aria-label', register ? (view==='queue'?'Research queue':'Profile matching audit') : candidates ? 'Potential parentage' : 'Recorded confidence changes');
    const head = table.createTHead().insertRow();
    for (const name of columns) {
      const th = node('th', name);
      th.scope = 'col'; head.append(th);
    }
    table.createTBody();
    results.replaceWith(region); region.append(table);
  }
  function comparison(rows, target=table, start=page*data.size) {
    const body = target.tBodies[0];
    body.replaceChildren();
    target.hidden = !rows.length;
    rows.forEach((row, index) => {
      const tr = body.insertRow();
      const cell = (...nodes) => {
        const td = tr.insertCell();
        td.dataset.label = columns[td.cellIndex];
        td.append(...nodes);
      };
      const refs = row.links || [], tags = row.tags;
      const related = i => refs[i] ? anchor(...refs[i]) : row.title;
      if (register) {
        const identity = node('div');
        identity.append(anchor(row.url,row.title));
        if (tags.priority) identity.append(node('p',tags.priority+' priority','meta'));
        cell(identity);
        cell(tags.status || tags.closure);
        cell(tags.kind);
        cell(tags.profiles || tags.match || 'Unassessed');
        const assessment = node('details',null,'identity-assessment');
        assessment.append(node('summary','Identity assessment'));
        if (row.detail) assessment.append(node('p',row.detail));
        if (tags.plan || tags.merged) assessment.append(node('p',tags.plan || tags.merged,'meta'));
        const links = node('p');
        const targets = refs.length ? refs : [[row.url,view==='profile-matches'?'View details':'Read entry']];
        targets.forEach(([url,label],i)=>{
          if(i)links.append(' · ');
          links.append(anchor(url,label));
          if(url.startsWith('people/p-'))links.append(peek('person',url,label));
        });
        assessment.append(links);
        cell(assessment, ...(data.review&&!row.closed?[editor(row)]:[]));
      } else if (candidates) {
        cell(String(start + index + 1));
        cell(related(0), node('p', [row.year, tags.area].filter(Boolean).join(' · '), 'meta'));
        cell(related(1), node('p', tags.role, 'meta'),node('p',row.detail,'meta'),
          ...(row.candidate_location?[node('p',row.candidate_location,'meta')]:[]));
        const calculated=Number.isFinite(row.score);
        if(calculated)cell(row.score+'/100',node('p','Search priority','meta'));
        else cell(Number.isFinite(row.estimate) ? row.estimate + '%' : 'Unrated', node('p', tags.confidence, 'meta'));
        const actions = node('p');
        actions.append(anchor(row.url, calculated?'Inspect lead':'Check link'));
        if (refs[2]) actions.append(' · ', related(2));
        const reading = (pair, fallback) => {
          const box=node('div',pair?.[1]||fallback);
          if(pair?.[0])box.append(' ',anchor(pair[0],'Read evidence'));
          return box;
        };
        const clue=reading(row.clue,'No supporting assessment published.');
        if(row.reasons?.length>1){
          const details=node('details'),list=node('ul');
          for(const reason of row.reasons.slice(1))list.append(node('li',reason));
          details.append(node('summary','Other factors'),list);clue.append(details);
        }
        cell(clue,actions);
        cell(reading(row.caution,'No specific caution published.'));
      } else {
        cell(row.reviewed_on || 'Undated');
        const people = node('div');
        for (const i of [1,2]) if (refs[i]) people.append(related(i));
        cell(people.childNodes.length ? people : row.title);
        cell(related(0), node('p', tags.kind, 'meta'));
        cell(tags.before + ' → ' + tags.after, node('p', tags.change, 'meta'));
        const sources = node('p');
        sources.append(anchor(row.url, 'Read finding'));
        refs.slice(3).forEach(ref => sources.append(' · ', anchor(...ref)));
        cell(row.detail, sources);
      }
    });
  }
  // Keep the first sixty results visible. Build one additional page at a
  // time, so expanding thousands of leads never creates a huge table.
  let overflow, nextTable, nextPage, extra=[], offset=0;
  const chunkSize=60;
  if(candidates){
    overflow=node('details',null,'match-overflow');
    const region=node('div',null,'table-wrap');
    nextTable=table.cloneNode(true);
    nextTable.setAttribute('aria-label','More parentage leads');
    region.append(nextTable);
    const remember=()=>saveQuery({page:'',leadPage:overflow.open?offset+2:''});
    nextPage=pager('More parentage leads',i=>{
      offset=i;showMore();remember();overflow.querySelector('summary').focus();
    });
    overflow.append(node('summary'),region,nextPage.element);
    overflow.ontoggle=()=>{
      if(overflow.open)showMore();
      else nextTable.tBodies[0].replaceChildren();
      remember();
    };
    table.parentElement.after(overflow);
  }
  function showMore(){
    const start=offset*chunkSize;
    comparison(extra.slice(start,start+chunkSize),nextTable,chunkSize+start);
    nextPage.update(offset,Math.ceil(extra.length/chunkSize));
  }
  function render(save) {
    const query = Object.fromEntries([...fields].map(([k,v]) => [k, v.value.trim()]));
    const terms = fold(query.q).split(/\s+/).filter(Boolean);
    const locations = fold(query.location).split(/\s+/).filter(Boolean);
    const active = Object.keys(data.facets).filter(k => query[k]);
    const matchesFacet = (row, k) => {
      if (k==='era' && earlyPeriods.has(query[k])) {
        const {first,last} = earlyPeriods.get(query[k]);
        return row.year>=first && row.year<=last;
      }
      if (view==='review' && k==='kind') {
        const conflict = ['Date conflict', 'Role conflict'].includes(row.tags.kind);
        if (query[k]==='Date/role conflict') return conflict;
        if (query[k]==='Maintained conclusion') return !conflict;
      }
      return row.tags?.[k] === query[k];
    };
    focusBar.hidden = !selected;
    selection?.update({from:query.from,to:query.to,country:query.region});
    const exactYear = query.from && query.from===query.to ? Number(query.from) : null;
    const found = rows.filter(r => (!selection || selection.matches(r.ids)) && (!selected || selectionId(r) === selected) &&
      (!query.person || r.people?.some(([id])=>id===query.person)) && terms.every(t => r.search.includes(t)) &&
      active.every(k => matchesFacet(r,k)) &&
      locations.every(term => fold(candidateOnly?.checked?r.candidate_location:r.terms).includes(term)) &&
      (!query.draft || (!r.closed && drafts.has(r.key) === (query.draft === 'staged'))) &&
      (!automatic || !Number.isFinite(r.score) || r.score >= Number(query.score)) &&
      (!query.minimum || (Number.isFinite(r.estimate) && r.estimate >= +query.minimum)) &&
      (!(query.from || query.to) || r.other_years?.includes(exactYear) ||
        (r.year != null && (!query.from || r.year >= +query.from) && (!query.to || r.year <= +query.to))));
    if (['title','reverse'].includes(query.order)) {
      found.sort((a,b) => a.title.localeCompare(b.title) * (query.order === 'reverse' ? -1 : 1));
    } else if (query.order === 'score') {
      found.sort((a,b) => (b.score??-1)-(a.score??-1));
    } else if (query.order === 'estimate') {
      found.sort((a,b) => (b.estimate||0)-(a.estimate||0));
    } else if (query.order) {
      found.sort((a,b) => (!a.year - !b.year) || (a.year - b.year) * (query.order === 'newest' ? -1 : 1));
    }
    exportRows.disabled = found.length === 0;
    exportRows.onclick = () => {
      const entries = found.map(({title, detail, tags, year, reviewed_on, url, links, estimate, clue, caution, score, reasons}) =>
        ({title, detail, tags, year, reviewed_on, estimate, url, links, clue, caution, score, reasons}));
      download(box.dataset.directory + '.json', JSON.stringify(entries, null, 2) + '\n');
    };
    if(view==='library'){
      showCollections.setAttribute('aria-pressed',String(!libraryList));
      showList.setAttribute('aria-pressed',String(libraryList));
      refine.hidden=!libraryList;
      if(libraryHeading){
        libraryHeading.querySelector('h2').textContent=libraryList ? query.kind||'All studies' : 'Explore the collections';
        libraryHeading.querySelector('.library-guide').hidden=libraryList;
      }
      results.classList.toggle('study-cards',!libraryList);
      if(!libraryList){
        collections(found);
        if(save)saveQuery({...query,topic:'',category:'',view:'',sort:'',display:page?'collections':'',page:page?page+1:''});
        return;
      }
    }
    const count = Math.ceil(found.length / data.size);
    page = Math.min(page, Math.max(0, count - 1));
    const batch = found.slice(page * data.size, (page + 1) * data.size);
    viewer?.replaceChildren();
    const grouped={notables:'connection','early-records':'era',transcriptions:'collection','source-copies':'route'};
    const group=query.display==='list'||(view==='transcriptions'&&(query.q||batch.length<2))?'':grouped[view];
    if (candidates) {
      comparison(found.slice(0,chunkSize),table,0);
      extra=found.slice(chunkSize);
      offset=0;
      overflow.hidden=!extra.length;
      overflow.querySelector('summary').textContent='Show '+extra.length.toLocaleString()+' more parentage lead'+(extra.length===1?'':'s');
      const requested=save?0:parseInt(params.get('leadPage'),10)||0;
      if((page>0||requested>1)&&extra.length){
        const start=requested>1?requested-2:Math.floor((page*data.size-chunkSize)/chunkSize);
        offset=Math.max(0,Math.min(start,Math.ceil(extra.length/chunkSize)-1));
        overflow.open=true;
      }
      if(!extra.length)overflow.open=false;
      if(overflow.open)showMore();
    }
    else if (columns) comparison(batch);
    else if (group&&(!query.order||view==='notables')) {
      const parts=new Map();
      for (const entry of batch) {
        const label=entry.tags?.[group]||'';
        if (!parts.has(label)) parts.set(label,[]);
        parts.get(label).push(entry);
      }
      results.replaceChildren(...[...parts].flatMap(([label,entries])=>{
        if (!label) return entries.map(entry=>item(entry));
        const chunk=node('li',null,'directory-section');
        const heading=node('h2',label);
        const list=node('ol',null,'reader-list');list.setAttribute('role','list');
        list.append(...entries.map(e=>item(e,3)));
        chunk.append(heading,list);
        if (view==='transcriptions') collectionHeading(chunk,heading,label);
        return [chunk];
      }));
    } else {
      results.replaceChildren(...batch.map(entry=>item(entry,embedded?3:2)));
      if(view==='transcriptions'&&!query.display&&!query.q&&!query.order&&batch.length===1)
        collectionHeading(results.firstElementChild,results.querySelector('h2'),batch[0].tags.collection);
    }
    if (data.review && selected && found.length===1) {
      const form = (columns?table:results).querySelector('.review-editor');
      if (form) form.open=true;
    }
    summary.textContent = found.length ? `${found.length.toLocaleString()} of ${rows.length.toLocaleString()} entries` :
      query.from && query.to && +query.from > +query.to ? 'The start year is later than the end year.' : 'No entries match these filters.';
    if(view==='library'&&found.length){
      const start=page*data.size;
      summary.textContent=found.length===1?'1 study':`${start+1}–${start+batch.length} of ${found.length.toLocaleString()} studies`;
    }
    if (candidates) {
      document.querySelector('[data-lead-count]').textContent=found.length.toLocaleString();
      maleOnly.checked=query.sex==='Male';
    }
    if(candidates && found.length) {
      const people=new Set(found.map(row=>row.links?.[0]?.[0])).size;
      const assessed=found.filter(row=>Number.isFinite(row.estimate)).length;
      summary.append(' · '+people.toLocaleString()+' '+(people===1?'profile':'profiles')+
        ' · '+assessed.toLocaleString()+' with a recorded estimate');
    }
    if(automatic){
      const calculated=found.filter(r=>Number.isFinite(r.score)).length;
      summary.append(' · '+calculated.toLocaleString()+' calculated '+(calculated===1?'lead':'leads'));
      if(!calculated && Number(query.score)>0)summary.append(' · Lower the minimum search priority to include weaker leads.');
      if(query.score==='40')query.score='';
      else if(!query.score)query.score='0';
    }
    nav.update(candidates?0:page, candidates?1:count);
    if (save) saveQuery({...Object.fromEntries(Object.keys(aliases).map(k => [k,''])),
      ...(sourceRecords ? {record:'',source:'',[selectionKey]:selected} : {}),
      ...(view === 'candidate-matches' ? {malesOnly:'',males_only:'',leadPage:overflow.open?offset+2:''} : {}),
      ...(data.review ? {item:selected} : {}), ...(view === 'queue' ? {review:''} : {}), ...query, ...(view==='library'?{topic:'',category:'',view:'',display:'list'}:{}),
      ...(['library','notables'].includes(view)?{sort:''}:{}),
      ...(chronology?{mode:eventModes.find(([,v])=>v===query.mode)?.[0]||'all'}:{}),
      ...(candidates?{location:candidateOnly.checked?'':query.location,candidateLocation:candidateOnly.checked?query.location:''}:{}),
      page: page ? page + 1 : ''});
    if (browse) {
      if (found.length) summary.append(' · Page '+(page+1)+' of '+count);
      numberLinks(count);
    }
  }
  controls.addEventListener('submit', e => {
    e.preventDefault();
    if(view==='library'){libraryList=true;page=0;render(true);}
  });
  fields.forEach(input => input.addEventListener(input.tagName === 'SELECT' ? 'change' : 'input', () => {
    if(view==='library')libraryList=true;
    if (earlyPeriods.size) {
      const era = fields.get('era');
      const period = earlyPeriods.get(era.value);
      if (period && input===era) {
        fields.get('from').value=fields.get('to').value='';
      } else if (period && (input===fields.get('from') || input===fields.get('to'))) {
        if (input===fields.get('from')) fields.get('to').value=period.last;
        else fields.get('from').value=period.first||'';
        era.value='';
      }
    }
    page = 0; render(true);
  }));
  if (selection) selection.onchange = () => {page=0;render(true);};
  controls.addEventListener('reset', e => {
    selection?.clear();
    e.preventDefault();
    selected='';
    fields.forEach(input => {input.value = '';});
    if(automatic)fields.get('score').value='40';
    if (candidates) candidateOnly.checked=false;
    if(overflow)overflow.open=false;
    page = 0; render(true); search.focus();
  });
  box.querySelector(':scope > .reader-pager')?.remove();
  if (candidates) {
    const bar=node('section',null,'match-filter-bar');
    const title=node('h2','Filter parentage leads');
    title.id='candidate-filter-heading';
    bar.setAttribute('aria-labelledby',title.id);
    const first=['to',automatic?'score':'minimum','role','location'].filter(k=>fields.has(k));
    const main=node('div',null,'reader-filters');
    for (const key of first) main.append(fields.get(key).parentElement);
    fields.get('to').parentElement.firstChild.textContent='Maximum year';
    const more=node('details',null,'browse-options');
    const additional=node('div',null,'reader-filters');
    for (const control of fields.values()) {
      if (!main.contains(control)) additional.append(control.parentElement);
    }
    more.append(node('summary','More filters'),additional);
    more.open=[...fields].some(([key,input])=>!first.includes(key) && input.value &&
      !(key==='sex' && input.value==='Male'));
    candidateOnly.onchange=()=>{page=0;render(true);};
    maleOnly.onchange=()=>{
      fields.get('sex').value=maleOnly.checked?'Male':'';
      page=0;render(true);
    };
    const checks=node('div',null,'match-checks');
    checks.append(field('Candidate location only',candidateOnly),field('Male subjects only',maleOnly));
    main.append(checks,reset);
    controls.replaceChildren(main,more,exportRows);
    bar.append(node('p','Limit the worklist','eyebrow'),title,controls);
    document.querySelector('.candidate-totals').before(bar);
    box.prepend(summary);
  } else if (chronology) {
    const options=node('details',null,'browse-options');
    const filters=node('div',null,'reader-filters');
    options.append(node('summary','More filters and export'),filters);
    const first=[search,fields.get('mode')].map(input=>input.parentElement);
    // Group views share date and place filters with the records and map links.
    const groupSelected=selection?.members&&!selection.id;
    options.open=groupSelected||[...fields].some(([key,input])=>!['mode','q'].includes(key)&&input.value);
    for (const control of [...controls.children]) if (!first.includes(control)) filters.append(control);
    controls.append(options);
    const help=node('p','Personal events describe the person’s life. A record can also mention a witness or relative. '+
      'Dates needing review include undated entries and conflicting vital dates. Later research is listed separately.','meta');
    box.prepend(controls,help,summary);
  } else if (browse || references) {
    const options=node('details',null,'browse-options');
    options.append(node('summary','Search and filter this list'),controls);
    options.open=[...fields.keys()].some(k=>params.has(k));
    document.querySelector('.browse-summary')?.remove();
    box.prepend(options,summary);
  } else box.prepend(controls, summary);
  if(view==='library'&&libraryHeading)libraryHeading.querySelector('div').append(summary);
  box.append(nav.element);
  if(fragmentPrefix)window.addEventListener('hashchange',revealCollection);
  if(!revealCollection())render(false);
})();

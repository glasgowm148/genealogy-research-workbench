/* The places map supplies the projection, pan, zoom, keyboard controls and clustering. */
window.GenealogyGeography = async api => {
  'use strict';
  const {geography, host, draw, fitPlaces, broad, people, personBy, places, placeBy, events, relationships, links,
    name, personId, personIdentifiers, year, regionOfPlace, assess, PARENT_KINDS, relativeIndex, givenPart, surnamePart, surnameFacets} = api;
  const {node, anchor, fold, field, select, saveQuery, pager, download} = window.GenealogyReader;
  const advanced = geography.dataset.geography === 'advanced-map';
  const site = window.GENEALOGY_SITE_DATA.site;
  const urls = {...site.place_urls, ...site.place_routes};
  const area = place => place ? regionOfPlace(place, 'Places without a broader jurisdiction') : '';
  const located = p => p && Number.isFinite(p.latitude) && Number.isFinite(p.longitude) && Math.abs(p.latitude)<=90 && Math.abs(p.longitude)<=180;
  if (geography.dataset.geography==='families') {
    const {root}=window.GenealogyReader;
    const region=geography.dataset.area;
    const guides=new Map([...document.querySelectorAll('[data-region-place]')].map(el=>[el.dataset.regionPlace,el]));
    const reveal=()=>{
      const area=document.getElementById(location.hash.slice(1));
      if(!area?.matches('[data-region-place]'))return;
      area.open=true;area.scrollIntoView({block:'start'});
    };
    if(guides.size){
      window.addEventListener('hashchange',reveal);
      reveal();
    }
    const params=new URLSearchParams(location.search), selectors=node('div',null,'reader-filters');
    const list=node('ul',null,'family-map-key'),detail=node('section',null,'place-inspector');
    const intro=node('p',null,'reader-count');intro.setAttribute('role','status');
    const q=node('input');q.type='search';q.placeholder='Place, family or study';q.value=params.get('place')||'';
    const points=new Map();
    for (const [id,total,groups,studies,records,pages,boundary] of window.GENEALOGY_FAMILY_PLACES||[]) {
      const p=placeBy.get(id);
      if (!p||(region && area(p)!==region)) continue;
      const text=fold([p.name,area(p),...pages.map(entry=>entry[1])].join(' '));
      points.set(id,{p,total,groups,studies,records,pages,text,boundary});
    }
    const areas=[...new Set([...points.values()].map(row=>area(row.p)))].sort();
    const filter=select([['','All regions'],...areas.map(name=>[name,name])]);
    if (areas.includes(params.get('region'))) filter.value=params.get('region');
    const reset=node('button','Reset map');reset.type='button';
    selectors.append(field('Find a study area',q));
    if(!region)selectors.append(field('Region',filter));
    selectors.append(reset);
    detail.hidden=true;
    list.setAttribute('aria-label','Study areas');
    const directory=node('div',null,'family-map-directory'),columns=node('div',null,'family-map-columns');
    directory.setAttribute('role','region');
    directory.setAttribute('aria-label','Study area list');
    directory.tabIndex=0;
    host.before(selectors,intro,columns);
    columns.append(host,directory);
    directory.append(detail,list);
    const quantity=(n,one,many=one+'s')=>n.toLocaleString()+' '+(n===1?one:many);
    const summary=row=>[quantity(row.total,'person','people'),quantity(row.groups,'family group'),
      quantity(row.studies,'study','studies'),quantity(row.records,'record')].join(' · ');
    // Numbered pins and the adjacent list are the keyboard equivalents of
    // the supplied shapes. A search removes a place from all three together.
    const firstMarker=host.querySelector('svg .map-marker');
    const outlines=api.svgEl('g',{class:'family-outlines','aria-hidden':'true'});
    const credits=node('p',null,'boundary-credit');
    if(firstMarker&&[...points.values()].some(row=>row.boundary)){
      firstMarker.before(outlines);
      host.querySelector('.map-panel').after(credits);
    }
    function drawAreas(chosen) {
      if(!outlines.isConnected)return;
      const shown=[], labels=new Set();
      for(const row of chosen){
        if(!row.boundary)continue;
        labels.add(row.boundary.credit);
        if(!row.outline){
          const shape=api.svgEl('g',{class:'family-boundary'});
          const label=api.svgEl('title');label.textContent=row.p.name+' · '+summary(row);shape.append(label);
          for(const d of row.boundary.paths)shape.append(api.svgEl('path',{d,'fill-rule':'evenodd'}));
          shape.addEventListener('click',()=>inspect(row.p,true));
          row.outline=shape;
        }
        row.outline.classList.toggle('selected',selected===row);
        shown.push(row.outline);
      }
      outlines.replaceChildren(...shown);
      credits.textContent=[...labels].join(' · ');credits.hidden=!labels.size;
    }
    let selected=null;
    const indicate=row=>{
      selected?.outline?.classList.remove('selected');
      selected=row;
      row?.outline?.classList.add('selected');
      for(const button of list.querySelectorAll('button'))button.setAttribute('aria-pressed',String(button.dataset.place===row?.p.id));
    };
    function inspect(p,focus) {
      const row=points.get(p.id);
      if (!row) return;
      indicate(row);
      if(focus&&located(p))fitPlaces?.(new Set([p.id]));
      const heading=node('h3');heading.tabIndex=-1;
      heading.append(anchor(root+urls[p.id],p.name));
      const entries=node('ul');
      for (const [url,label] of row.pages) {
        const li=node('li');li.append(anchor(root+url,label));entries.append(li);
      }
      const more=node('p',null,'reader-links');
      more.append(anchor(root+'family-groups.html?q='+encodeURIComponent(p.name),'All matching families'),
                  anchor(root+'map.html?q='+encodeURIComponent(p.name),'Explore the records'));
      const guide=guides.get(p.id);
      if(guide){
        const read=anchor('#'+guide.id,'Local studies and families');
        read.onclick=()=>{guide.open=true;};
        more.append(read);
      }
      const close=node('button','Close place');close.type='button';
      close.onclick=()=>{
        const opener=list.querySelector('[aria-pressed=true]');
        detail.hidden=true;indicate(null);
        (opener||host.querySelector('svg')||q).focus();
      };
      detail.replaceChildren(heading,node('p',summary(row)),entries,more,close);
      detail.hidden=false;
      const caption=host.querySelector('.map-caption');
      if (caption) caption.textContent=p.name+' · '+summary(row);
      directory.scrollTop=0;
      if (focus) heading.focus();
    }
    let limit=12;
    const more=node('button','Show more study areas');more.type='button';list.after(more);
    function show(save,resetPage=true) {
      if (resetPage) limit=12;
      const terms=fold(q.value).trim().split(/\s+/).filter(Boolean);
      const chosen=[...points.values()].filter(r=>(!filter.value||area(r.p)===filter.value)&&terms.every(t=>r.text.includes(t)))
        .sort((a,b)=>b.studies-a.studies||b.total-a.total||a.p.name.localeCompare(b.p.name));
      chosen.forEach((row,i)=>{row.rank=i+1;});
      const markers=new Map(chosen.filter(r=>located(r.p)).map(r=>[r.p.id,[r]]));
      if(resetPage){detail.hidden=true;selected=null;directory.scrollTop=0;}
      drawAreas(chosen);
      if (draw) draw(markers,[],resetPage);
      intro.textContent=quantity(chosen.length,'study area')+' · '+markers.size+' with a mapped location';
      list.replaceChildren(...chosen.slice(0,limit).map(r=>{
        const li=node('li'),button=node('button',r.p.name);
        button.type='button';button.dataset.place=r.p.id;button.onclick=()=>inspect(r.p,true);
        button.setAttribute('aria-pressed',String(selected===r));
        const rank=node('span',String(r.rank),'region-rank');
        rank.setAttribute('aria-hidden','true');
        li.append(rank,button,node('span',summary(r),'meta'));
        const links=node('div',null,'area-links');
        for(const [path,title] of r.pages.slice(0,4))links.append(anchor(root+path,title));
        if(links.childElementCount)li.append(links);
        if(!located(r.p))li.append(node('span','No map coordinates','meta'));
        return li;
      }));
      more.hidden=chosen.length<=limit;
      if (save) saveQuery({place:q.value.trim(),region:filter.value});
    }
    host.addEventListener('placepicked',e=>inspect(e.detail,false));
    q.oninput=filter.onchange=()=>show(true);
    reset.onclick=()=>{q.value=filter.value='';show(true);q.focus();};
    more.onclick=()=>{limit+=12;show(false,false);list.children[limit-12]?.querySelector('button').focus();};
    if (!draw) host.append(node('p','No public coordinates supplied. Choose a place in the list.'));
    show(false);
    return;
  }
  const owners = new Map(events.map(e => [e.id,new Set(e.participant_ids || [])]));
  for (const p of people) for (const eid of p.event_ids || []) owners.get(eid)?.add(p.id);
  const records = events.map(e => ({
    place:placeBy.get(e.place_id), y:year(e.date), date:e.date || 'Undated', type:e.kind.replaceAll('_', ' '),
    title:e.description || '', ids:[...owners.get(e.id)], source:'event', precision:e.date_precision,
    nonPrincipals:e.non_principal_ids
  }));
  for (const row of window.GENEALOGY_RECORD_PLACES || []) {
    records.push({place:placeBy.get(row.p), y:row.y, date:row.date || row.y || 'Undated', type:row.k,
                  title:row.t, url:row.u, ids:row.ids, source:'record', quality:row.quality, basis:row.basis});
  }
  for (const r of records) {
    r.region = area(r.place);
    r.evidence = r.source==='event'?'profile':r.quality||'unrated';
    r.search = fold([r.place?.name,r.region,r.date,r.type,r.title,...r.ids.map(pid => {
      const p = personBy.get(pid);
      return [name(p),pid,p?.external_id].join(' ');
    })].join(' '));
  }
  const chronological = (a,b) => (a.y ?? Infinity) - (b.y ?? Infinity);
  records.sort(chronological);
  const params = new URLSearchParams(location.search);
  const replaced=advanced?window.GenealogyMapParameters(params,people):{};
  const selection = await window.GenealogyReader.readSelection(window.GENEALOGY_SITE_DATA);
  // Earlier map bookmarks used a short code for several jurisdictions.
  // Use the project's public region labels, never a substring of a place name.
  const country = params.has('region') ? '' : params.get('country');
  const countryGroups = new Map([
    ['america',['United States','United States of America','USA','US','U.S.A.','U.S.','America']],
    ['oceania',['Australia / New Zealand','Australia','New Zealand','NZ','Oceania']],
    ['england',['England / Wales','England','Wales','England and Wales']],
    ['ireland',['Ireland / Ulster','Ireland','Northern Ireland','Ulster','Republic of Ireland']],
    ['canada',['Canada']], ['scotland',['Scotland']]
  ]);
  const otherCountry = country === 'other';
  const regionNames = [...new Set(places.map(area))];
  let countryOption = '', countryAreas;
  if (countryGroups.has(country) || otherCountry) {
    const aliases = new Set((otherCountry ? [...countryGroups.values()].flat() : countryGroups.get(country)).map(fold));
    countryAreas = new Set([...regionNames,''].filter(label => aliases.has(fold(label.trim())) !== otherCountry));
    if (countryAreas.size === 1 && !otherCountry) params.set('region',[...countryAreas][0]);
    else {
      // Keep a group, even one with no matches, visible and clearable.
      countryOption = otherCountry ? 'Other / unknown' : countryGroups.get(country)[0];
      while (regionNames.includes(countryOption)) countryOption += ' (group)';
      params.set('region',countryOption);
    }
  } else if (country) {
    const match = regionNames.find(label=>fold(label)===fold(country));
    if (match) params.set('region',match);
  }
  const tools = node('form', '', 'reader-filters geography-filters');
  tools.setAttribute('aria-label', 'Filter map and table');
  const fields = new Map();
  function control(key, label, input, container = tools) {
    input.name = key;
    if (input.type === 'checkbox') input.checked = params.get(key) === '1';
    else if (input.tagName === 'SELECT') input.value = params.has(key) &&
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
  const region = control('region', 'Country or region', menu([...regionNames,countryOption]));
  const groupedCountry = () => countryOption && region.value === countryOption;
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
  const families=new Map(), familyChoices=[];
  for (const [id,title,members] of window.GENEALOGY_MAP_FAMILIES||[]) {
    const group={id,title};
    for (const pid of members) families.set(pid,group);
    familyChoices.push([id,title]);
  }
  if (families.size<people.length) familyChoices.push(['unconnected','No connected family']);
  const nameInputs = new Map();
  const collectionChoices = new Map();
  const studyNames=new Map((window.GENEALOGY_SITE_DATA.studies||[]).map(s=>[s.id,s.title]));
  // A multi-selection remains distinct from a single-region bookmark.
  const regionZoom=new Map();
  let regionPanel,fitVisible;
  function checklist(key,label,options) {
    // Even a single region can be switched off and restored from a link.
    if (!options.length || (key!=='regions'&&options.length<2&&!params.has(key))) return;
    const section=node('details',null,'geo-checks');
    const header=node('summary',label), choices=node('div'),entries=new Map();
    const actions=node('div',null,'reader-links');
    section.append(header,actions,choices);
    if (key==='regions') {
      regionPanel=section;
      section.classList.add('geo-regions');
      section.open=true;
    } else refinements.append(section);
    let preset;
    try {preset=JSON.parse(params.get(key));} catch {preset=null;}
    if (!Array.isArray(preset) && params.has(key)) {
      const requested=new Set(params.getAll(key).flatMap(v=>v.split(/[~,]/)).map(v=>fold(v.trim())));
      if (key==='regions'&&requested.has('britain')) {
        for (const region of ['england','wales','great britain']) requested.add(region);
      }
      preset=options.filter(([id,title])=>requested.has(fold(id))||requested.has(fold(title))).map(([id])=>id);
    }
    for (const [id,title] of options) {
      const input=node('input');input.type='checkbox';input.value=id;input.checked=!Array.isArray(preset)||preset.includes(id);
      entries.set(id,input);
      const item=node('label');item.append(input,title);
      if(key==='regions'&&fitPlaces){
        const pair=node('div',null,'geo-region'),points=new Set();
        const zoom=node('button','Fit');zoom.type='button';
        zoom.setAttribute('aria-label','Zoom to '+title);
        zoom.onclick=()=>fitPlaces(points);
        regionZoom.set(id,{zoom,points});
        pair.append(item,zoom);choices.append(pair);
      }else choices.append(item);
      input.onchange=()=>filter();
    }
    for (const [title,checked] of [['All',true],['None',false]]) {
      const button=node('button',title);button.type='button';button.setAttribute('aria-label',title+' · '+label);
      button.onclick=()=>{for (const el of entries.values()) el.checked=checked;filter();};
      actions.append(button);
    }
    if(key==='regions'&&fitPlaces){
      fitVisible=node('button','Fit visible');
      fitVisible.type='button';
      fitVisible.onclick=()=>{
        const ids=new Set();
        for(const {points} of regionZoom.values())for(const id of points)ids.add(id);
        if(ids.size)fitPlaces(ids);
      };
      actions.append(fitVisible);
    }
    collectionChoices.set(key,{entries,header,label});
    const restricted=[...entries.values()].some(el=>!el.checked);
    if (restricted && key!=='regions') {section.open=true;refinements.open=true;}
  }
  function checked(key) {
    const group=collectionChoices.get(key);
    if (!group) return null;
    const ids=[...group.entries].filter(([,input])=>input.checked).map(([id])=>id);
    group.header.textContent=group.label+' · '+ids.length+' of '+group.entries.size;
    return ids.length===group.entries.size?null:new Set(ids);
  }
  let sex, study, familyIndex, missing, vital, estimated, excluded, exactPlace;
  const {marriedInto,suffix}=surnameFacets(site.catalogue_surname);
  const flags=new Map();
  const vitalPlaces=new Map();
  if (advanced) for (const row of records) {
    if (row.source!=='event'||!['birth','death'].includes(row.type)) continue;
    for (const id of row.ids) {
      if (row.nonPrincipals?.includes(id)) continue;
      if (!vitalPlaces.has(id)) vitalPlaces.set(id,{birth:[],death:[],birthRows:[],deathRows:[]});
      vitalPlaces.get(id)[row.type+'Rows'].push(row);
      if (row.place) vitalPlaces.get(id)[row.type].push(fold(row.place.name));
    }
  }
  if (advanced) {
    const sexLabels = {M:'Male', F:'Female', U:'Unknown', X:'Other', '?':'Unrecorded'};
    const sexes = [...new Set(people.map(p=>p.sex || '?'))].sort();
    sex = control('sex', 'Sex as recorded', select([['','All'],...sexes.map(id=>[id,sexLabels[id]||id])]),more);
    const studies = new Set(people.flatMap(p=>p.study_ids||[]));
    const choices = (window.GENEALOGY_SITE_DATA.studies||[]).filter(s=>studies.has(s.id))
      .sort((a,b)=>a.title.localeCompare(b.title)).map(s=>[s.id,s.title]);
    if (choices.length) study = control('study','Study or group',select([['','All'],...choices]),more);
    checklist('regions','Include regions',[...new Set(places.map(area))].sort().map(v=>[v,v]));
    checklist('groups','Include study groups',choices);
    checklist('clusters','Include connected families',familyChoices);
    checklist('evidence','Evidence', [...new Set(records.map(r=>r.evidence))].sort().map(id=>[id,
      id==='profile'?'Profile events':id==='unrated'?'Citation quality unstated':'Citations · '+id.replaceAll('_',' ')]));
    checklist('precisions','Location precisions',[...new Set(records.map(r=>r.place?.precision||'unstated'))].sort().map(id=>[id,id]));
    const unresolved=node('input');unresolved.type='checkbox';
    control('unresolved','Missing person or map point',unresolved,more);
    missing=control('missingParents','Missing parents',select([['','Any family'],['one','At least one parent missing'],
      ['both','Both parents missing'],['father','Father missing'],['mother','Mother missing']]),more);
    vital=control('missingVital','Missing vital location',select([['','Any vital places'],['any','Birth or death place missing'],
      ['birth','Birth place missing'],['death','Death place missing']]),more);
    estimated=control('estimated','Date certainty',select([['','All dates'],['only','Estimated dates'],['exclude','Exclude estimated dates']]),more);
    excluded=control('excludeDeath','Exclude death places',node('input'),more);excluded.type='search';excluded.placeholder='Separate places with commas';
    exactPlace=control('locationSearch','Recorded place contains',node('input'),more);exactPlace.type='search';
    for (const [key, label] of [['first','Given name'],['last','Surname'],['spouse','Partner’s name'],
        ['father','Father’s name'],['mother','Mother’s name'],['child','Child’s name'],['sibling','Sibling’s name']]) {
      const input = control(key, label, node('input'), more);
      input.type = 'search';
      nameInputs.set(key,input);
    }
    const choicesBox=node('div',null,'geo-flags');
    for (const [key,label] of [['has_children','Has descendants'],['has_profile','Has an external profile'],
        ['suffix','Has a name suffix'],['estimated_location','Approximate locations only'],
        ['married_surname',site.catalogue_surname && 'Women who married a '+site.catalogue_surname]]) {
      if (!label) continue;
      const input=node('input');input.type='checkbox';
      flags.set(key,control(key,label,input,choicesBox));
    }
    more.append(choicesBox);
    refinements.append(node('p','All person filters must match the same participant. Each relative is matched separately. Disproved links are excluded.','meta'));
  }
  const extraInputs = [...more.querySelectorAll('input,select')];
  const engaged=f=>f.type==='checkbox'?f.checked:f.value;
  const flag=key=>flags.get(key)?.checked;
  refinements.open ||= extraInputs.some(engaged);
  function peopleMatching(a,b,branch,includedStudies,clusters) {
    const omit=fold(excluded?.value||'').split(/[,;]+/).map(s=>s.trim()).filter(Boolean);
    const active = new Map([...nameInputs].filter(([,el])=>el.value.trim())
      .map(([k,el])=>[k,fold(el.value.trim()).split(/\s+/)]));
    if (!active.size && !sex?.value && !study?.value && !a.size && !b.size && !branch &&
        !omit.length && !vital?.value && !missing?.value && !includedStudies && !clusters && !heads?.checked &&
        ![...flags].some(([key,input])=>key!=='estimated_location' && input.checked)) return null;
    const relatives = [...active.keys()].filter(k=>k!=='first' && k!=='last');
    const hasWords = (words, text) => words.every(w=>text.includes(w));
    if ((relatives.length||missing?.value||flag('married_surname')) && !familyIndex) familyIndex=relativeIndex();
    const kept = new Set();
    for (const p of people) {
      if ((a.size || b.size) && !a.has(p.id) && !b.has(p.id)) continue;
      if (branch && !branch.has(p.id)) continue;
      if (heads?.checked && (hasParent.has(p.id) || !children.has(p.id) ||
          (minimum.value && descendantCount(p.id) < +minimum.value))) continue;
      if (sex?.value && (p.sex||'?')!==sex.value) continue;
      if (flag('has_profile') && !p.external_id) continue;
      if (flag('has_children') && !children.get(p.id)?.size) continue;
      if (flag('suffix') && !suffix(p)) continue;
      if (study?.value && !p.study_ids?.includes(study.value)) continue;
      if (clusters&&!clusters.has(families.get(p.id)?.id||'unconnected')) continue;
      if (includedStudies&&!p.study_ids?.some(id=>includedStudies.has(id))) continue;
      const locations=vitalPlaces.get(p.id);
      if (omit.length&&locations?.death.some(d=>omit.some(x=>d.includes(x)))) continue;
      if (vital?.value&&(vital.value==='any'?locations?.birth.length&&locations?.death.length:locations?.[vital.value].length)) continue;
      if (active.has('first') && !hasWords(active.get('first'),givenPart(p.names||[]))) continue;
      if (active.has('last') && !hasWords(active.get('last'),surnamePart(p.names||[]))) continue;
      if (relatives.length||missing?.value||flag('married_surname')) {
        const rel=familyIndex.relatives(p.id, active.has('sibling'));
        if (flag('married_surname')&&!marriedInto(p,rel.spouse)) continue;
        if (missing?.value) {
          const f=rel.father.length,m=rel.mother.length;
          if (missing.value==='one'?f&&m:missing.value==='both'?f||m:rel[missing.value].length) continue;
        }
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
    const end=advanced?1900:1899;
    for (const [text,lo,hi] of [['Before 1700',null,1699],['1700–1799',1700,1799],['1800–'+end,1800,end],
                             [(end+1)+' onwards',end+1,null],['Full range',null,null]]) {
      if (lo > max || (hi != null && hi < min)) continue;
      const b = node('button', text); b.type = 'button';
      b.onclick = () => {from.value = lo || ''; to.value = hi || ''; filter();};
      options.append(b);
    }
  }
  const peopleByName = [...people].sort((a,b)=>name(a).localeCompare(name(b)));
  const children = new Map(), parentLinks = [];
  // The map retains the public assessment for each line, including disputed alternatives.
  for (const r of relationships) {
    if (!PARENT_KINDS.includes(r.kind.toLowerCase()) || assess(r).level === 'disproved') continue;
    if (!children.has(r.object_id)) children.set(r.object_id, new Set());
    children.get(r.object_id).add(r.subject_id);
    parentLinks.push([r.subject_id, r.object_id, assess(r)]);
  }
  const origins = node('div','','reader-filters journey-controls');
  const parents = parentLinks;
  const hasParent = new Set(parents.map(([c])=>c));
  const descendantCount = window.GenealogyGraph.descendants(parents);
  const roots = advanced && control('roots','People to choose from',select([
    ['','All people'],['heads','Family heads'],['parents','People with children']
  ]),origins);
  const minimum = advanced && control('descendants','Minimum descendants',node('input'),origins);
  if (minimum) {minimum.type='number';minimum.min='0';minimum.max=String(people.length);}
  function personMenu(key, label,container=origins) {
    const overlay=container!==origins;
    const line = node('div',null,'geo-picker');
    const search = node('input');
    search.type = 'search';
    search.placeholder = 'Find a name or ID';
    line.append(field('Find ' + label.toLowerCase(), search));
    const picker = control(key, label, select([['','All people']]), line);
    const refresh = id => {
      const terms = fold(search.value).trim().split(/\s+/);
      const candidates = peopleByName.filter(p => {
        if (overlay) {
          if (key==='movementRoot'&&!children.has(p.id)) return false;
        } else if (roots.value && (!children.has(p.id) || (roots.value==='heads' && hasParent.has(p.id)))) return false;
        if (!overlay&&minimum.value && descendantCount(p.id)<Number(minimum.value)) return false;
        const text=fold([name(p),...personIdentifiers(p),...(p.names||[]).map(n=>n.value)].join(' '));
        return terms.every(t => text.includes(t));
      });
      const exact=personId(search.value.trim());
      const index=exact ? candidates.findIndex(p => p.id===exact) : -1;
      if (index>0) candidates.unshift(...candidates.splice(index,1));
      const shortlist = candidates.slice(0,100);
      if (personBy.has(id) && !shortlist.some(p => p.id === id)) shortlist.unshift(personBy.get(id));
      picker.replaceChildren(new Option(search.value || !overlay&&(roots.value || minimum.value) ? `${candidates.length} matches · choose one` : overlay?'None selected':'All people',''));
      for (const p of shortlist) {
        const count = roots.value || minimum.value ? ' · ' + descendantCount(p.id) + ' descendants' : '';
        picker.add(new Option(name(p) + ' · ' + (p.external_id || p.id) + count, p.id));
      }
      picker.value = personBy.has(id) ? id : overlay&&search.value&&candidates.length===1?candidates[0].id:'';
    };
    refresh(params.get(key));
    search.oninput = () => {refresh(''); filter();};
    container.append(line);
    return {picker, refresh, reset() {search.value=''; refresh('');}};
  }
  const first = advanced && personMenu('person','First person');
  const other = advanced && personMenu('compare','Second person');
  if (advanced && selection.id && !first.picker.value) first.refresh(selection.id);
  selection.onchange = () => {
    if (advanced && !selection.members) first.reset();
    filter();
  };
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
  const movement=node('details',null,'geo-paths');
  let individualPath, familyPath, connect;
  if (advanced) {
    movement.append(node('summary','Movement paths'));
    individualPath=personMenu('movement','Journey subject',movement);
    familyPath=personMenu('movementRoot','Journey family head',movement);
    connect=node('input');connect.type='checkbox';connect.id='show-movement-paths';
    control('paths','Connect their dated places',connect,movement);
    if (individualPath.picker.value||familyPath.picker.value) {
      movement.open=true;
      connect.checked=params.get('paths')!=='0';
    }
    movement.append(node('p','A family path draws each descendant’s sequence separately. Paths do not change the record selection.','hint'));
    origins.append(movement);
  }
  const layers = node('section', null, 'geo-layers');
  const context = node('div', null, 'geo-context');
  const modeButtons = node('div', null, 'geo-switch');
  const pinButtons = node('div', null, 'geo-switch geo-pin-switch');
  const pinCaption = node('p',null,'meta');
  const panelTotal = node('p',null,'geo-panel-total tool-intro');
  const legend = node('div', null, 'geo-line-key');
  const firstYear = years.reduce((min, y) => Math.min(min, y), Infinity);
  const cutoff = firstYear < 1700 ? 1699 : firstYear + 49;
  const early = records.filter(r => located(r.place) && r.y != null && r.y <= cutoff);
  const stages = branches.flatMap(b => (b.anchors || []).filter(a => located(placeBy.get(a.place_id)))
    .map(a => ({place:placeBy.get(a.place_id), date:b.date || 'Undated', title:b.name + ' · ' + a.title,
      type:'Timeline context', url:a.url, matched:[], overlay:'timeline', summary:a.summary})));
  let timelineLayer, earlyLayer, pinMode, heads;
  if (advanced) {
    function toggle(key, text, container) {
      const input = node('input'); input.type = 'checkbox';
      return control(key, text, input, container);
    }
    pinMode = control('pins', 'Map pins', select([['','Locations'],['people','Individuals']]), layers);
    heads = toggle('major','Only family heads with children',layers);
    if (stages.length) {
      timelineLayer = toggle('timeline', 'Y-DNA timeline · ' + stages.length + ' stages', layers);
      timelineLayer.parentElement.classList.add('timeline-key');
      layers.append(node('p','Interpretive places from published studies. These points do not locate a genetic ancestor.','hint'),
        anchor('paternal-timeline.html','Read the timeline'));
    }
    if (early.length) {
      earlyLayer = toggle('early', 'Early mentions through ' + cutoff + ' · ' + early.length, layers);
      earlyLayer.parentElement.classList.add('early-key');
      layers.append(anchor('early-records.html?to=' + cutoff, 'Read early records'));
    }
    if (early.length || stages.length) layers.append(node('p','Context layers stay visible when you filter records. Exports contain only filtered rows.','hint'));
    for (const [key,label] of [['documented','Documented'],['uncertain','Uncertain'],['unassessed','Unassessed'],['conflict','In conflict']]) {
      const mark = node('span', label); mark.dataset.assessment = key; legend.append(mark);
    }
  }
  function family(id,all=false) {
    const seen = new Set();
    if (!id) return seen;
    const todo = [[id, 0]];
    const depth = all || generations.value === 'all' ? Infinity : Number(generations.value);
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
  if (advanced) {
    grouping.add(new Option('County or district','county'));
    if (studyNames.size) grouping.add(new Option('Study groups','study'));
    if (['county','study'].includes(params.get('group'))&&[...grouping.options].some(o=>o.value===params.get('group'))) grouping.value=params.get('group');
  }
  const exportButton = node('button','Export visible data'); exportButton.type='button'; views.append(exportButton);
  const csvButton = node('button','Download table CSV'); csvButton.type='button'; views.append(csvButton);
  const detail = node('section', null, 'place-inspector'); detail.hidden=true;
  function closePlace() {
    detail.hidden=true;
    host.querySelector('.map-panel > svg')?.focus();
  }
  detail.addEventListener('keydown',e=>{
    if(e.key!=='Escape'||e.defaultPrevented)return;
    e.preventDefault();
    closePlace();
  });
  let updateMap, locationList;
  const table = node('table'), caption = node('caption','Matching records');
  const head = table.createTHead(), body = table.createTBody();
  table.prepend(caption);
  const wrap = node('div',null,'table-wrap'); wrap.append(table);
  const nav = pager('Map results', next => {page = next; tableRows(); caption.focus();});
  caption.tabIndex = -1;
  const personColumns = [
    ['person','Individual'],['suffix','Suffix'],['studies','Study groups'],['spouse','Spouse or partner'],
    ['father','Father'],['mother','Mother'],['birth','Birth'],['birth_location','Birth place'],
    ['death','Death'],['death_location','Death place'],['recorded_location','Recorded in'],
    ['descendants','Descendants'],['evidence','Evidence'],['profile_id','External profile'],
    ['events','Events'],['citations','Citations'],['first_year','First year'],['last_year','Last year']
  ];
  const essential=['person','birth','death','recorded_location','descendants','events','citations'];
  const columnPicker=node('details',null,'geo-checks geo-columns'), columnList=node('div');
  const actions=node('div',null,'reader-links'), columns=new Map();
  const requested=new Set((params.get('columns')||'').split(','));
  const excludedColumns=new Set((params.get('hideColumns')||'').split(/[~,]/));
  const visibleColumns=()=>personColumns.filter(([key])=>columns.get(key).checked);
  const individualTable=()=>advanced && grouping.value==='person';
  const chooseColumns=keys=>columns.forEach((input,key)=>{input.checked= !keys || keys.includes(key);});
  const columnOrder = node('div',null,'reader-filters geo-order');
  const order = advanced && control('personOrder','Order individuals',select([
    ['','Most records'],['name','Name'],['earliest','First record'],['latest','Last record'],['descendants','Most descendants']
  ]),columnOrder);
  if (advanced) {
    for (const [key,title] of personColumns) {
      const input=node('input');input.type='checkbox';input.value=key;input.disabled=key==='person';
      input.checked=input.disabled||(params.get('columns')?requested.has(key):!excludedColumns.has(key));
      input.onchange=()=>filter();
      const row=node('label');row.append(input,title);columnList.append(row);columns.set(key,input);
    }
    for (const [label,keys] of [['Show all',null],['Essential columns',essential]]) {
      const b=node('button',label);b.type='button';b.onclick=()=>{chooseColumns(keys);filter();};actions.append(b);
    }
    columnPicker.append(node('summary','Columns'),actions,columnList);
    results.append(columnOrder,columnPicker);
  }
  const hierarchy=advanced && window.GenealogyMapTable({
    params,results,control,families,personCells,visibleColumns,order,
    update(next,rebuild) {
      if (next!==undefined) page=next;
      if (rebuild) buildTable();else tableRows();
    }
  });
  table.id='research-table';
  results.append(wrap,nav.element);
  if (advanced) {
    const panel = node('section',null,'geo-side'), explorer = node('div',null,'geo-workspace');
    const primary = node('div',null,'geo-primary'), top = node('div',null,'geo-bar');
    const open = node('button','Show filters'), close = node('button','Hide filters');
    const narrow = window.matchMedia?.('(max-width: 760px)') || {matches:false};
    const shade = node('div',null,'geo-shade');
    shade.setAttribute('aria-hidden','true');
    const displayGroup = node('div',null,'geo-display-group');
    const modes=node('div');
    const pins=node('div',null,'geo-pin-group');
    pins.append(node('p','View','eyebrow'),pinButtons,pinCaption);
    displayGroup.append(node('p','Display','eyebrow'),modes,pins);
    if (draw && !params.size) display.value='map';
    const main=host.closest('main');
    const mapLinks=main.querySelector(':scope > .reader-links');
    function adaptPanel(){
      const overlay=narrow.matches && !panel.hidden;
      primary.inert=overlay;
      shade.hidden=!overlay;
      if (mapLinks) {
        if (overlay) panelTitle.after(mapLinks);
        else top.append(mapLinks);
      }
    }
    panel.id = 'map-sidebar';
    panel.setAttribute('aria-label','Map filters');
    for (const button of [open,close]) {
      button.type='button'; button.setAttribute('aria-controls',panel.id);
    }
    function showPanel(show, focus=true) {
      panel.hidden= !show; open.hidden=show;
      explorer.classList.toggle('geo-wide', !show);
      displayGroup.hidden=!show || !draw;
      if(show)modes.append(modeButtons);
      else top.insertBefore(modeButtons,summary);
      adaptPanel();
      for (const button of [open,close]) button.setAttribute('aria-expanded',String(show));
      if (focus) (show ? close : open).focus();
    }
    open.onclick=()=>showPanel(true);
    close.onclick=shade.onclick=()=>showPanel(false);
    panel.addEventListener('keydown',e=>{
      if(e.key==='Escape' && !e.defaultPrevented && narrow.matches){
        e.preventDefault();showPanel(false);
      }
    });
    narrow.addEventListener?.('change',adaptPanel);
    modeButtons.setAttribute('role','group'); modeButtons.setAttribute('aria-label','Display mode');
    for (const [value,label] of [['map','Map'],['table','Table'],['','Both']]) {
      const button=node('button',label);button.type='button';button.dataset.view=value;
      button.onclick=()=>{
        display.value=value;filter();
        if(narrow.matches && !panel.hidden)showPanel(false);
      };
      modeButtons.append(button);
    }
    pinButtons.setAttribute('role','group'); pinButtons.setAttribute('aria-label','Pin grouping');
    for (const [key,title] of [['','Locations'],['people','Individuals']]) {
      const button=node('button',title);button.type='button';button.dataset.pins=key;
      button.onclick=()=>{pinMode.value=key;filter();};
      pinButtons.append(button);
    }
    modeButtons.hidden= !draw;
    top.append(open,modeButtons,summary);
    const panelTitle=node('div',null,'geo-bar');panelTitle.append(node('h2','Family map'),close,panelTotal);
    locationList=window.GenealogyLocationList({
      host,detail,personBy,personLink,vitalPlaces,
      relatives:id=>{familyIndex ||= relativeIndex();return familyIndex.relatives(id,false);}
    });
    const guide=node('details',null,'geo-guide');
    guide.append(node('summary','About the map'));
    for(const p of main.querySelectorAll(':scope > .lead'))guide.append(p);
    const intro=main.querySelector(':scope > .eyebrow');
    const heading=main.querySelector(':scope > h1');
    if(intro)panelTitle.querySelector('h2').before(intro);
    heading?.classList.add('sr-only');
    if(regionPanel)pinMode.closest('label').after(regionPanel);
    views.prepend(pinMode.closest('label'));
    panel.append(panelTitle,displayGroup,layers,guide,locationList.menu,node('h3','Search and dates'),tools,options,refinements,
      node('h3','People and movements'),origins,legend,
      node('p','The first line is green and the second is purple. Descendant groups include uncertain parent links. Each journey connects one person’s dated events.','hint'),
      node('h3','Table and downloads'),views);
    host.before(explorer); explorer.append(panel,shade,primary);
    primary.append(top,host,detail,context,results);
    showPanel(!narrow.matches || (!params.has('display') && !params.has('view')), false);
  } else {
    updateMap=window.GenealogyRecordMap({host, tools, options, refinements, views, summary, results, detail, draw,
      fields, clear, located, broad, filter});
  }
  if (!draw) {host.append(node('p','No public coordinates supplied. The table includes unlocated records.','empty-state')); display.disabled=true;}
  let page = 0, found = [], byPlace, tableData = [];
  function personLink(id) {return anchor(links[id], name(personBy.get(id)));}
  function placeLink(p) {return p ? anchor(urls[p.id],p.name) : 'No place supplied';}
  const participantNote=(row,id)=>row?.nonPrincipals?.includes(id)?' (mentioned)':'';
  function names(ids, row) {
    const span = node('span');
    ids.forEach((id,i) => {if (i) span.append(', '); span.append(personLink(id),participantNote(row,id));});
    return ids.length ? span : '—';
  }
  function personCells(row, csv=false) {
    familyIndex ||= relativeIndex();
    const person=personBy.get(row.key), rel=familyIndex.relatives(row.key,false), vital=vitalPlaces.get(row.key);
    function labels(ids) {return csv ? ids.map(id=>name(personBy.get(id))).join(' | ') : names(ids);}
    function placesFor(rows) {
      const seen=new Map(rows.filter(r=>r.place).map(r=>[r.place.id,r.place]));
      if (csv) return [...seen.values()].map(p=>p.name).join(' | ');
      if (!seen.size) return '—';
      const span=node('span');let n=0;
      for (const p of seen.values()) {if (n++) span.append(', ');span.append(placeLink(p));}
      return span;
    }
    const values={
      person:()=>csv?name(person):personLink(row.key), suffix:()=>suffix(person),
      studies:()=>(person.study_ids||[]).map(id=>studyNames.get(id)).filter(Boolean).join(' | '),
      father:()=>labels(rel.father), mother:()=>labels(rel.mother), spouse:()=>labels(rel.spouse),
      birth:()=>vital?.birthRows.map(r=>r.date).join(' | '), death:()=>vital?.deathRows.map(r=>r.date).join(' | '),
      birth_location:()=>placesFor(vital?.birthRows||[]), death_location:()=>placesFor(vital?.deathRows||[]),
      recorded_location:()=>placesFor(row.records), descendants:()=>descendantCount(row.key),
      evidence:()=>[...new Set([...(person.qualities||[]),...row.records.map(r=>r.nonPrincipals?.includes(row.key)?'mention in '+r.type+' record':r.type)])].join(' | '),
      profile_id:()=>person.external_id, events:()=>row.events, citations:()=>row.cited,
      first_year:()=>row.first, last_year:()=>row.last
    };
    return visibleColumns().map(([key])=>{const v=values[key]();return v==null||v===''?(csv?'':'—'):v;});
  }
  function buildTable() {
    const by = grouping.value;
    columnPicker.hidden=columnOrder.hidden=!individualTable();
    const headings = individualTable() ? visibleColumns().map(([,title])=>title) : by ? [({region:'Region',place:'Location',person:'Person',county:'County or district',study:'Study group'})[by],
                           'Events','Citations','First year','Last year'] : ['Date','Record','Place','People','Precision'];
    head.replaceChildren();
    const tr = head.insertRow();
    headings.forEach(h => {const th=node('th',h);th.scope='col';tr.append(th);});
    if (!by) tableData = found;
    else {
      const groups = new Map();
      for (const row of found) {
        const parts=row.place?.name.split(',').map(p=>p.trim()).filter(Boolean)||[];
        const county=['county','district'].includes(row.place?.precision)?row.place.name:parts.length>=3?parts.slice(-2).join(', '):'';
        const keys = by==='study'?[...new Set(row.matched.flatMap(id=>personBy.get(id)?.study_ids||[]))]:
          by==='county'?[county]:by==='region'?[row.region]:by==='place'?[row.place?.id]:row.matched;
        if (by==='study'&&!keys.length) keys.push('');
        for (const key of keys) {
          if (!groups.has(key)) groups.set(key,{key,events:0,cited:0});
          const x = groups.get(key);
          if (individualTable()) (x.records??=[]).push(row);
          if (row.source === 'record') {
            (x.citations??=new Set()).add(row.url);
            x.cited=x.citations.size;
          } else x.events++;
          if (row.y) {x.first ??= row.y; x.last = row.y;}
        }
      }
      tableData = [...groups.values()].sort((a,b) => b.events + b.cited - a.events - a.cited);
      if (individualTable() && order.value) {
        const compare={
          name:(a,b)=>name(personBy.get(a.key)).localeCompare(name(personBy.get(b.key))),
          earliest:(a,b)=>(a.first??Infinity)-(b.first??Infinity),
          latest:(a,b)=>(b.last??-Infinity)-(a.last??-Infinity),
          descendants:(a,b)=>descendantCount(b.key)-descendantCount(a.key)
        };
        tableData.sort(compare[order.value]);
      }
    }
    if (hierarchy) tableData=hierarchy.arrange(tableData,tr,individualTable());
    page = 0; tableRows();
  }
  function tableRows() {
    const by = grouping.value, size = 50;
    caption.textContent = `${tableData.length.toLocaleString()} ${individualTable()?'individuals':by ? 'groups' : 'records'}`;
    body.replaceChildren();
    function render(row) {
      const tr = body.insertRow();
      if (individualTable()) tr.className='individual-table-row';
      const cells = individualTable() ? personCells(row) : by ? [
        by==='study'?studyNames.get(row.key)||'No study':by==='person'?personLink(row.key):
          by==='place'?placeLink(placeBy.get(row.key)):row.key||'Unknown',
        row.events, row.cited, row.first || '—', row.last || '—'
      ] : [row.date, row.url ? anchor(row.url,row.title) : row.type, placeLink(row.place), names(row.matched,row), row.place?.precision || 'Unstated'];
      for (const cell of cells) tr.insertCell().append(cell);
      if (['first','other','both'].includes(row.group)) tr.dataset.line = row.group;
    }
    const grouped=hierarchy&&hierarchy.page(body,page,size,head.rows[0].cells.length,render);
    if (grouped) {page=grouped.current;nav.update(page,grouped.pages);}
    else {
      for (const row of tableData.slice(page*size,page*size+size)) render(row);
      nav.update(page, Math.ceil(tableData.length / size));
    }
  }
  host.addEventListener('placepicked', e => {
    const p = e.detail, rows = byPlace.get(p.id) || [];
    const title = node('h2'); title.append(placeLink(p));
    const ul = node('ul');
    for (const row of rows.slice(0,20)) {
      const li = node('li', row.date + ' · ');
      li.append(row.url ? anchor(row.url,row.title) : row.type);
      if (row.url?.startsWith('references/r-')) li.append(window.GenealogyReader.peek('record',row.url,row.title,'Source & detail'));
      if (row.matched.length) li.append(' · ', names(row.matched));
      if (row.basis==='linked event') li.append(' · Location from a linked event');
      if (row.overlay) li.append(row.overlay==='early' ? ' · Early mention' : ' · Timeline context');
      ul.append(li);
    }
    const close = node('button','Close place'); close.onclick = closePlace;
    detail.replaceChildren(title,node('p',`${rows.length} records · ${p.precision || 'Precision unspecified'} · ${p.latitude}, ${p.longitude}`),
                           ul,close);
    if (broad.has(p.precision)) detail.insertBefore(node('p','This point represents a broad area. Its coordinates do not establish an exact address.','note'),ul);
    const audit=locationList?.audit(rows);
    if (audit) detail.insertBefore(audit,close);
    if (rows.length > 20) detail.insertBefore(node('p','First 20 results. Open the place for more.'),close);
    detail.hidden=false;
    host.querySelector('.map-caption').textContent=`${p.name} · ${rows.length} matching records. ${advanced?"Details below the map.":"See Explore the locations."}`;
  });
  function addContext() {
    context.replaceChildren();
    const overlays = [];
    if (timelineLayer?.checked) overlays.push(...stages);
    if (earlyLayer?.checked) {
      const visible = new Set(found);
      for (const r of early) {
        if (visible.has(r) && pinMode.value !== 'people') r.overlay='early';
        else overlays.push({...r,matched:r.ids,overlay:'early'});
      }
    }
    for (const row of overlays) {
      if (!byPlace.has(row.place.id)) byPlace.set(row.place.id, []);
      byPlace.get(row.place.id).push(row);
    }
    if (timelineLayer?.checked || earlyLayer?.checked) {
      const show = (rows,label) => {
        const group = node('details'), list = node('ul');
        group.append(node('summary',label + ' · ' + rows.length),list);
        const more = node('button','Show more places');more.type='button';
        let next = 0;
        function advance() {
          for (const row of rows.slice(next,next+30)) {
            const li=node('li',row.date + ' · ');
            li.append(row.url ? anchor(row.url,row.title) : row.type,' · ',placeLink(row.place));
            if (row.summary) li.append(' — ' + row.summary);
            list.append(li);
          }
          next += 30; more.hidden = next >= rows.length;
        }
        more.onclick=advance; group.append(more); advance(); context.append(group);
      };
      if (timelineLayer?.checked) show(stages,'Y-DNA timeline context');
      if (earlyLayer?.checked) show(early,'Early documentary context');
    }
  }
  // Keep bookmarkable context when crossing between maps. Do not apply
  // advanced-only constraints to a page which cannot show or clear them.
  function updateMapLinks() {
    const target=advanced?'map.html':'advanced-map.html', path=new URL(target,location.href).pathname;
    const controls=['q','from','to','region','source','kind','dateMode','location','precision','view','group'];
    const query=new URLSearchParams(location.search);
    if (advanced) {
      const shared=new Set([...controls,'person','fromPerson','scope','familyGroup','studyGroup','placeGroup','place']);
      for (const key of [...query.keys()]) if (!shared.has(key)) query.delete(key);
    }
    // Include unsaved changes too, for file readers that restrict replaceState.
    query.delete('country');
    for (const key of controls) {
      const value=fields.get(key).value;
      if (value && !(key==='group'&&advanced&&['county','study'].includes(value))) query.set(key,value);
      else query.delete(key);
    }
    if (groupedCountry()) {
      query.delete('region');
      query.set('country',country);
    }
    if (!advanced) {
      const browse=geography.querySelector('.record-map-browse');
      if (browse) {
        // Keep the same records (including unplaced ones) when switching to the full table.
        const records=new URLSearchParams(query), tableOnly=display.value==='table';
        if (tableOnly) records.delete('view');
        else records.set('view','table');
        browse.href='map.html'+(records.size?'?'+records:'');
        browse.textContent=tableOnly?'Back to the record map':'Browse all matching records';
      }
      if (query.has('branch')) {
        if (!query.has('familyGroup')) query.set('familyGroup',query.get('branch'));
        query.delete('branch');
      }
    }
    const link=target+(query.size?'?'+query:'')+(advanced?'':location.hash);
    for (const a of document.querySelectorAll('.reader-links a, .selected-person a, #nav-family a')) {
      if (a.pathname===path) a.setAttribute('href',link);
    }
  }
  function filter(save = true, resetView = false) {
    const terms=fold(q.value.trim()).split(/\s+/);
    if (advanced && first.picker.value !== selection.id) selection.pick(first.picker.value);
    const countryActive = groupedCountry();
    selection.update({from:from.value,to:to.value,country:countryActive ? country : region.value});
    const a = advanced ? family(first.picker.value) : new Set();
    if (!selection.place) for (const id of selection.members || []) a.add(id);
    const b = advanced ? family(other.picker.value) : new Set();
    const traces=connect?.checked?family(familyPath.picker.value,true):new Set();
    if (connect?.checked && individualPath.picker.value) traces.add(individualPath.picker.value);
    const branch = dna && dna.value && new Set(branches.find(r=>r.id===dna.value).people.map(p=>p[0]));
    const regions=checked('regions'),groups=checked('groups');
    const clusters=checked('clusters'), evidence=checked('evidence'), precisions=checked('precisions');
    const selected = !selection.place && selection.members?.size===0 ? new Set() : peopleMatching(a,b,branch,groups,clusters);
    const placeTerms=fold(exactPlace?.value||'').trim().split(/\s+/).filter(Boolean);
    const activeCount = extraInputs.filter(engaged).length+[regions,groups,clusters,evidence,precisions].filter(Boolean).length;
    summaryFilters.textContent = (advanced ? 'People, relatives and locations' : 'Dates and locations') +
      (activeCount ? ' · ' + activeCount + ' active' : '');
    const onlyUndated = time.value==='only';
    from.disabled = to.disabled = onlyUndated;
    options.querySelectorAll('input,button').forEach(el=>el.disabled=onlyUndated);
    sliders.forEach(sync => sync());
    const journeys = new Map(), persons = new Set(), earliestPlace = new Map(), sourceUrls = new Set();
    byPlace = new Map();
    const pinned = new Set(), individuals = pinMode?.value === 'people';
    for (const row of early) delete row.overlay;
    let citations=0, mapped=0;
    found = records.filter(r => {
      if (selection.place && r.place?.id!==selection.place) return false;
      if ((mode.value && mode.value !== r.source) || (kind.value && r.type !== kind.value) ||
          (countryActive ? !countryAreas.has(r.region) : region.value && r.region !== region.value) ||
          (precision.value && r.place?.precision!==precision.value) ||
          !terms.every(t=>r.search.includes(t))) return false;
      if (regions&&!regions.has(r.region)) return false;
      if (evidence&&!evidence.has(r.evidence)) return false;
      if (precisions&&!precisions.has(r.place?.precision||'unstated')) return false;
      if (fields.get('unresolved')?.checked && located(r.place) && r.ids.length) return false;
      if (flag('estimated_location') && r.place?.precision !== 'approximate') return false;
      if (placeTerms.length&&!placeTerms.every(t=>fold(r.place?.name).includes(t))) return false;
      if (estimated?.value) {
        const approximate=['approximate','estimated','about','circa','decade'].includes(r.precision)||
          /^(?:c\.?|circa|est|abt|about|cal|estimated)\b/i.test(String(r.date));
        if (approximate!==(estimated.value==='only')) return false;
      }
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
        const pins = individuals ? r.matched.filter(id=>!pinned.has(id)) : r.matched;
        if (!individuals || pins.length) {
          if (!byPlace.has(r.place.id)) byPlace.set(r.place.id,[]);
          if (individuals) pins.forEach(id=>pinned.add(id));
          byPlace.get(r.place.id).push(individuals ? {...r,matched:pins} : r);
        }
        if (advanced && lines.value==='family' && r.source==='event' && r.y) {
          for (const pid of r.matched) {
            if ((a.size || b.size) && !a.has(pid) && !b.has(pid)) continue;
            if (!earliestPlace.has(pid)) earliestPlace.set(pid,r.place);
          }
        }
        if (advanced && (!lines.value||traces.size) && r.y && (r.source==='event'||mode.value==='record')) {
          for (const pid of r.matched) {
            if (!traces.has(pid)&&(lines.value||!a.has(pid)&&!b.has(pid))) continue;
            if (!journeys.has(pid)) journeys.set(pid, []);
            const path = journeys.get(pid);
            if (path.at(-1)?.id !== r.place.id) path.push(r.place);
          }
        }
      }
      return true;
    });
    const paths = [...journeys].filter(([,p])=>p.length>1).map(([id,p])=>
      [traces.has(id)?'#97540e':a.has(id)?'#20684d':'#824783',p,null,'Recorded places · '+name(personBy.get(id))]);
    const journeysShown=paths.length;
    if (advanced && lines.value==='family') {
      const connections = new Set();
      for (const [c,p,assessment] of parents) {
        const start=earliestPlace.get(p), end=earliestPlace.get(c);
        if (!start || !end || start===end) continue;
        const status = ['possible','probable'].includes(assessment.family) ? 'uncertain' : assessment.family;
        const key=JSON.stringify([[start.id,end.id].sort(),status]);
        if (connections.has(key)) continue;
        connections.add(key);
        paths.push([b.has(c)?'#824783':'#20684d',[start,end],status,assessment.words]);
      }
    }
    const count = (n,label,many=label+'s') => n+' '+(n===1?label:many);
    summary.textContent = [count(found.length-citations,'event'),count(sourceUrls.size,'citation'),
      count(persons.size,'person','people'),count(byPlace.size,'mapped place'),(found.length-mapped)+' without coordinates'].join(' · ');
    if (advanced && lines.value==='family') summary.textContent += ' · Lines join the earliest dated places shown for each parent and child.';
    if (!onlyUndated && from.value && to.value && +from.value > +to.value) summary.textContent = 'The start year is later than the end year.';
    detail.hidden = true;
    host.hidden = display.value==='table' && Boolean(draw);
    results.hidden = display.value==='map' && Boolean(draw);
    if (advanced) {
      if (traces.size) summary.textContent+=' · '+journeysShown+' movement paths with two or more dated places.';
      if (individuals) summary.textContent += ' · ' + pinned.size + ' people at their earliest matching mapped place.';
      panelTotal.textContent=count(found.length,'matching record')+' · '+count(byPlace.size,'mapped place');
      pinCaption.textContent=individuals?'One pin at each person’s earliest matching place.':'One pin per mapped location.';
      for (const button of pinButtons.children) button.setAttribute('aria-pressed',String(button.dataset.pins===pinMode.value));
      legend.hidden=lines.value!=='family';
      context.hidden=host.hidden;
      for (const button of modeButtons.children) button.setAttribute('aria-pressed',String(button.dataset.view===display.value));
      addContext();
      locationList.update(byPlace);
      for (const {points} of regionZoom.values()) points.clear();
      for (const id of byPlace.keys()) regionZoom.get(area(placeBy.get(id)))?.points.add(id);
      for (const {zoom,points} of regionZoom.values()) zoom.disabled=host.hidden||!points.size;
      if (fitVisible) fitVisible.disabled=host.hidden||!byPlace.size;
    }
    if (updateMap) updateMap(found,byPlace);
    if (draw) draw(byPlace, paths, true);
    buildTable();
    exportButton.disabled=!found.length;
    csvButton.disabled=!tableData.length;
    if (save) saveQuery({...replaced,hideColumns:'',...(hierarchy?hierarchy.settings():{}),...Object.fromEntries([...fields].map(([key,f])=>[key,f.type==='checkbox'?(f.checked?'1':''):f.value])),
      country:countryActive ? country : '',region:countryActive ? '' : region.value,
      view:resetView ? '' : advanced && !display.value ? 'both' : display.value,
      paths:advanced&&(individualPath.picker.value||familyPath.picker.value)?(connect.checked?'1':'0'):connect?.checked?'1':'',
      columns:advanced&&visibleColumns().length<personColumns.length?visibleColumns().map(([key])=>key).join(','):'',
      ...Object.fromEntries(Object.entries({regions,groups,clusters,evidence,precisions})
        .map(([key,values])=>[key,values?JSON.stringify([...values]):'']))});
    updateMapLinks();
  }
  // Export all matching rows, including pages beyond the one shown in the table.
  csvButton.onclick = () => {
    const cell = value => {
      let s=String(value??'');
      if (typeof value==='string' && /^\s*[=+\-@]/.test(s)) s="'"+s;
      return '"'+s.replaceAll('"','""')+'"';
    };
    const by=grouping.value;
    const rows = [individualTable() ? [...visibleColumns().map(([key])=>key),'id'] : by ? [by,'events','citations','first_year','last_year','id'] :
      ['date','kind','description','place','people','precision','latitude','longitude','public_ids','citation']];
    for (const r of tableData) {
      if (individualTable()) {
        rows.push([...personCells(r,true),r.key]);
      } else if (by) {
        const title = by==='person' ? name(personBy.get(r.key)) :
          by==='place' ? placeBy.get(r.key)?.name || 'No place supplied' : by==='study'?studyNames.get(r.key)||'No study':r.key || 'Unknown';
        rows.push([title,r.events,r.cited,r.first,r.last,by==='region'?'':r.key]);
      } else {
        rows.push([r.date,r.type,r.title,r.place?.name,r.matched.map(id=>name(personBy.get(id))+participantNote(r,id)).join(' | '),
          r.place?.precision,r.place?.latitude,r.place?.longitude,r.matched.join(' | '),r.url]);
      }
    }
    download('mapped-'+(by||'records')+'.csv', rows.map(row=>row.map(cell).join(',')).join('\r\n')+'\r\n','text/csv;charset=utf-8');
  };
  exportButton.onclick = () => download('mapped-records.json', JSON.stringify(found.map(r=>({
    date:r.date, kind:r.type, description:r.title, source:r.url, people:r.matched,
    non_principal_ids:r.nonPrincipals?.filter(id=>r.matched.includes(id)),
    place:r.place?.name, latitude:r.place?.latitude, longitude:r.place?.longitude, precision:r.place?.precision
  })),null,2)+'\n');
  fields.forEach(f=>f.addEventListener(f.tagName==='SELECT'||f.type==='checkbox'?'change':'input',()=>filter()));
  tools.onreset = e => {
    e.preventDefault();
    fields.forEach(f=>{if (f.type==='checkbox') f.checked=false;else f.value='';});
    for (const {entries} of collectionChoices.values()) for (const el of entries.values()) el.checked=true;
    selection.clear();
    if (advanced) {
      first.reset(); other.reset(); individualPath.reset(); familyPath.reset(); chooseColumns(null); hierarchy.reset();
      if (draw) display.value='map';
    }
    filter(true,true);
  };
  filter(false);
};

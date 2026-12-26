/* Individual map rows can be grouped without changing the selected people or the download. */
(() => {
  'use strict';
  const {node,select,saveQuery} = window.GenealogyReader;
  const compare = new Intl.Collator(undefined,{numeric:true,sensitivity:'base'});
  // A link from an earlier edition can use the public profile ID and split the map and table modes.
  window.GenealogyMapParameters = (params,people) => {
    const replaced={};
    function fallback(key,value) {
      if (value && !params.has(key)) params.set(key,value);
    }
    function consume(key) {
      const value=params.get(key);
      if (params.has(key)) replaced[key]='';
      return value;
    }
    for (const [alias,key] of Object.entries({
      firstName:'first',lastName:'last',surname:'last',tableLocation:'locationSearch',earlyBearers:'early',
      ydna:'timeline',majorRoots:'major',generations:'depth',minDescendants:'descendants',hasDescendants:'has_children',
      hasProfile:'has_profile',hasSuffix:'suffix',estimatedLocation:'estimated_location',marriedSurname:'married_surname',
      rootA:'person',rootB:'compare',dateFrom:'from',dateTo:'to',until:'to',year:'to',
      missingLocation:'missingVital',glasgowWives:'married_surname',path:'paths'
    })) fallback(key,consume(alias));
    if (!params.has('regions')) {
      const countries=['scotland','ireland','britain'].filter(k=>params.get(k)==='1');
      if (countries.length) params.set('regions',countries.join(','));
    }
    for (const key of ['scotland','ireland','britain']) consume(key);
    if (['1','0'].includes(params.get('lines'))) params.set('lines',params.get('lines')==='1'?'family':'off');
    if (consume('males')==='1') fallback('sex','M');
    if (consume('undated')==='1') fallback('dateMode','include');
    if (consume('relationships')==='1') fallback('lines','family');
    fallback('source',({profiles:'event',records:'record'})[consume('basis')]);
    if (params.get('missingParents')==='1') params.set('missingParents','one');
    if (params.get('missingVital')==='1') params.set('missingVital','any');
    if (['individuals','locations','roots'].includes(params.get('view'))) {
      if (params.get('view')==='roots') fallback('roots','heads');
      if (params.get('view')==='individuals') fallback('pins','people');
      params.delete('view');
    }
    const display=consume('display');
    if (display==='table') {
      fallback('group','person');fallback('groupClusters','1');
    }
    if (display==='table'||display==='map') fallback('view',display);
    if (params.get('locationLevel')==='3') params.delete('locationLevel');
    for (const key of ['movement','movementRoot','person','compare']) {
      const external=params.get(key);
      if (!external || people.some(p=>p.id===external)) continue;
      const matches=people.filter(p=>p.external_id===external || p.alternate_ids?.includes(external));
      if (matches.length===1) params.set(key,matches[0].id);
    }
    return replaced;
  };
  function locationLevels(row) {
    // A birth in the selection takes precedence, then the earliest placed record in the selection.
    const first=row.records.find(r=>r.place&&r.source==='event'&&r.type==='birth') || row.records.find(r=>r.place);
    const p=first?.place, parts=p?.name.split(',').map(s=>s.trim()).filter(Boolean)||[];
    const county=['county','district'].includes(p?.precision)?p.name:parts.length>=3?parts.at(-2):'';
    return [
      ['country',first?.region||'Unplaced',first?.region||''],
      ['county',county||'Area unspecified',county],
      ['location',p?.name||'No recorded place',p?.id||'']
    ];
  }
  function groups(rows,options,families) {
    const root={children:new Map(),items:[]};
    for (const row of rows) {
      const family=families.get(row.key), levels=[];
      if (options.family) levels.push(['cluster',family?.title||'No connected family',family?.id||'']);
      if (options.locations) levels.push(...locationLevels(row).slice(0,options.level));
      const multiple=new Set(row.records.map(r=>r.region).filter(Boolean)).size>1;
      let parent=root;
      const path=[];
      for (const [kind,title,key] of levels) {
        path.push([kind,key]);
        if (!parent.children.has(key)) parent.children.set(key,{
          kind,title,id:JSON.stringify(path),depth:path.length,children:new Map(),items:[],n:0,families:new Set(),multiple:0
        });
        const group=parent.children.get(key);
        group.n++;
        if (family) group.families.add(family.id);
        if (multiple) group.multiple++;
        parent=group;
      }
      parent.items.push(row);
    }
    // Keep the chosen sort order inside each named group and use stable labels for the groups.
    const ordered=[],branches=[];
    function visit(parent) {
      parent.sorted=[...parent.children.values()].sort((a,b)=>compare.compare(a.title,b.title));
      for (const group of parent.sorted) {
        branches.push(group);visit(group);
      }
      for (const row of parent.items) ordered.push(row);
    }
    visit(root);
    return {root,ordered,branches};
  }
  window.GenealogyMapTable = ({params,results,control,families,personCells,visibleColumns,order,update}) => {
    const bar=node('div',null,'reader-filters map-group-options');
    const checkbox=(key,label)=>{
      const input=node('input');input.type='checkbox';
      return control(key,label,input,bar);
    };
    const family=checkbox('groupClusters','Group by family');
    const locations=checkbox('groupLocations','Group by location');
    const level=control('locationLevel','Location detail',select([
      ['','Level 3 · Locality'],['2','Level 2 · County or area'],['1','Level 1 · Country or region']
    ]),bar);
    const toggle=node('button','Collapse all');toggle.type='button';
    family.id='table-group-clusters';locations.id='table-group-locations';level.id='table-location-level';
    toggle.id='table-toggle-location-groups';
    bar.append(toggle);
    const note=node('p','Location groups use the matching birth place, then the earliest placed record in the selection.','hint');
    results.append(bar,note);
    let state,collapsed=new Set(),sort=params.get('tableSort')||'',descending=params.get('direction')==='desc';
    const enabled=()=>family.checked||locations.checked;
    const settings=()=>({tableSort:sort,direction:sort&&descending?'desc':''});
    function reset() {
      collapsed.clear();sort='';descending=false;
    }
    for (const input of [family,locations,level]) input.addEventListener('change',()=>collapsed.clear());
    order.addEventListener('change',()=>{sort='';descending=false;});
    function header(tr,rows) {
      const columns=visibleColumns();
      if (!columns.some(([key])=>key===sort)) sort='';
      const index=columns.findIndex(([key])=>key===sort);
      if (index>=0) {
        const keys=new Map(rows.map(row=>[row,personCells(row,true)[index]]));
        rows.sort((a,b)=>{
          const va=keys.get(a),vb=keys.get(b);
          if (va===''||vb==='') return Number(va==='')-Number(vb==='');
          return compare.compare(va,vb)*(descending?-1:1);
        });
      }
      for (const [i,[key,title]] of columns.entries()) {
        const th=tr.cells[i],button=node('button',title);
        th.dataset.column=key;
        button.type='button';button.setAttribute('aria-label','Sort by '+title);
        if (sort===key) th.setAttribute('aria-sort',descending?'descending':'ascending');
        button.onclick=()=>{
          descending=sort===key?!descending:false;sort=key;order.value='';
          saveQuery({...settings(),personOrder:''});
          update(0,true);
          results.querySelector('th[aria-sort] button')?.focus();
        };
        th.replaceChildren(button);
      }
    }
    function arrange(rows,tr,active) {
      bar.hidden=!active;note.hidden=!active||!locations.checked;level.disabled=!locations.checked;
      if (!active) {state=null;return rows;}
      header(tr,rows);
      if (!enabled()) {toggle.disabled=true;state=null;return rows;}
      state=groups(rows,{family:family.checked,locations:locations.checked,level:+level.value||3},families);
      toggle.disabled=!state.branches.length;
      return state.ordered;
    }
    function line(group,body,columns) {
      const tr=body.insertRow(), th=node('th'), button=node('button');
      tr.className='map-group-row '+group.kind+'-group-row';
      th.colSpan=columns;th.style.setProperty('--level',group.depth-1);
      button.type='button';button.setAttribute('aria-expanded',String(!collapsed.has(group.id)));
      button.dataset.branch=group.id;
      const n=group.n,m=group.families.size;
      button.append(node('strong',group.title),node('span',n.toLocaleString()+(n===1?' person':' people')+
        (group.kind==='cluster'?'':' · '+m.toLocaleString()+(m===1?' family':' families'))+
        (group.multiple?' · '+group.multiple.toLocaleString()+' in multiple regions':'')));
      button.onclick=()=>{
        if (collapsed.has(group.id)) collapsed.delete(group.id);else collapsed.add(group.id);
        update();
        const replacement=[...body.querySelectorAll('[data-branch]')].find(b=>b.dataset.branch===group.id);
        (replacement||toggle).focus({preventScroll:true});
      };
      th.append(button);tr.append(th);
    }
    toggle.onclick=()=>{
      if (!state) return;
      if ([...state.root.children.values()].every(g=>collapsed.has(g.id))) collapsed.clear();
      else collapsed=new Set(state.branches.map(g=>g.id));
      update(0);
    };
    function page(body,number,size,columns,render) {
      if (!state) return null;
      const entries=[];
      function visit(parent,path) {
        if (parent!==state.root && collapsed.has(parent.id)) {entries.push({path});return;}
        for (const child of parent.sorted) visit(child,[...path,child]);
        for (const item of parent.items) entries.push({path,item});
      }
      visit(state.root,[]);
      toggle.textContent=state.root.children.size&&[...state.root.children.values()].every(g=>collapsed.has(g.id))?'Expand all':'Collapse all';
      const pages=Math.ceil(entries.length/size),current=Math.max(0,Math.min(number,pages-1));
      const drawn=new Set();
      for (const {path,item} of entries.slice(current*size,(current+1)*size)) {
        for (const group of path) if (!drawn.has(group)) {drawn.add(group);line(group,body,columns);}
        if (item) render(item);
      }
      return {current,pages};
    }
    return {arrange,page,settings,reset};
  };
})();

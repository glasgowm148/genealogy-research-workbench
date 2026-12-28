/* Project the filtered public catalogue as an expandable family forest.
   A rendering choice between parents never modifies a recorded assessment. */
(() => {
  'use strict';
  const weights = {documented:4, probable:3, possible:2, unknown:1, disproved:0};
  const add = (index, key, item) => {
    if (!index.has(key)) index.set(key, []);
    index.get(key).push(item);
  };
  const truth=value=>/^(1|true|yes)$/i.test(value||'');
  function translate(params) {
    const names = {
      lastScope:'last_scope',dateType:'date_type',from:'year_from',to:'year_to',locationType:'place_type',
      location:'place',excludeDeath:'exclude_place',excludeLocation:'exclude_place',cluster:'study',
      recordType:'record_type',changeRelationship:'change_relationship',changeConfidence:'change_confidence',
      changeAction:'change_action',groupLocation:'group_location',groupFamily:'group_branch',
      locationLevel:'location_detail',gender:'sex',missingFather:'missing_father',missingMother:'missing_mother',
      missingProfile:'no_external',needsUpdate:'needs_update',descendants:'has_children',
      wives:'married_surname',glasgowBirth:'born_surname'
    };
    // Only numeric ranges belong to the catalogue. Keep referral parameters
    // such as ?from=elsewhere intact when restoring and clearing filters.
    for (const key of ['from','to']) if (!/^-?\d+$/.test(params.get(key))) delete names[key];
    for (const [key,canonical] of Object.entries(names)) {
      if (params.has(key)&&!params.has(canonical)) params.set(canonical,params.get(key));
    }
    for (const k of ['missing_father','missing_mother','no_external','needs_update','has_children',
      'born_surname','married_surname','group_location','group_branch','groupTree','exact','suffix']) {
      if (params.has(k)) params.set(k,truth(params.get(k))?'1':'');
    }
    if (params.has('excludeDeath')&&!params.has('excludeLocation')&&!params.has('place_type')) params.set('place_type','death');
    if (truth(params.get('original'))&&!params.has('evidence')) params.set('evidence','original');
    if (truth(params.get('males'))&&!params.has('sex')) params.set('sex','M');
    if (params.has('sex')) {
      const v=params.get('sex').toLowerCase();
      params.set('sex',({male:'M',m:'M',female:'F',f:'F'})[v]||'');
    }
    const band=params.get('change_confidence');
    if (band==='confident'||band==='uncertain') params.set('change_confidence',band==='confident'?'documented':'unrated');
    if (params.has('sort')) {
      const [field,direction]=params.get('sort').split(':');
      const specialised={updatePriority:'priority',fatherConfidence:'father-changes',significance:'significance'};
      if (direction) params.set('sort',specialised[field]||(field==='changeConfidence'?'changes':field)+(direction==='desc'?'-desc':''));
    }
    if (params.has('location_detail')) {
      const v=params.get('location_detail');
      params.set('location_detail',({country:'1',county:'2',locality:'3',parish:'3'})[v]||v);
    }
    if (params.get('view')==='tree') {params.set('groupTree','1');params.delete('view');}
    return [...Object.keys(names),'males','original'];
  }

  // Connect each set of matches to its first member by shortest recorded
  // paths. Partner and sibling steps can join paths but never imply descent.
  function connect(seeds, neighbours) {
    const keep=new Set(seeds), seen=new Set();
    for (const start of seeds) {
      if (seen.has(start)) continue;
      const todo=[start], previous=new Map();
      seen.add(start);
      for (const id of todo) for (const next of neighbours.get(id)||[]) {
        if (seen.has(next)) continue;
        seen.add(next);todo.push(next);previous.set(next,id);
        if (seeds.has(next)) {
          let at=id;
          while (!keep.has(at)) {keep.add(at);at=previous.get(at);}
        }
      }
    }
    return keep;
  }

  function build(ids, matches, edges, opts={}) {
    const up=new Map(), down=new Map(), neighbours=new Map(), links=[];
    const threshold=opts.evidence==='documented'?4:opts.evidence==='supported'?3:1;
    for (const edge of edges) {
      const {child,parent,grade}=edge;
      if (child===parent || !ids.has(child) || !ids.has(parent) || (weights[grade]??1)<threshold) continue;
      links.push(edge);
      add(neighbours,child,parent);add(neighbours,parent,child);
      if (!edge.other) {add(up,child,edge);add(down,parent,child);}
    }
    const seeds=new Set(opts.focus && ids.has(opts.focus)?[opts.focus]:[...matches].filter(id=>ids.has(id)));
    const included=opts.paths?connect(seeds,neighbours):new Set(seeds);
    function expand(depth, index, upward) {
      const max=depth==='all'?Infinity:Number(depth||0);
      if (!max) return;
      const seen=new Set(seeds), queue=[...seeds].map(id=>[id,0]);
      for (const [id,n] of queue) {
        if (n>=max) continue;
        for (const item of index.get(id)||[]) {
          const other=upward?item.parent:item;
          if (seen.has(other)) continue;
          seen.add(other);included.add(other);queue.push([other,n+1]);
        }
      }
    }
    expand(opts.ancestors,up,true);expand(opts.descendants,down,false);
    const chosen=new Map(), alternatives=new Map(), others=new Map();
    const score=e=>(e.role===opts.parent?10:0)+(weights[e.grade]??1);
    const order=new Map([...included].map((id,i)=>[id,i]));
    for (const id of included) {
      const candidates=(up.get(id)||[]).filter(e=>included.has(e.parent))
        .sort((a,b)=>score(b)-score(a)||order.get(a.parent)-order.get(b.parent));
      const unique=new Map();
      for (const e of candidates) if (!unique.has(e.parent)) unique.set(e.parent,e);
      const [main,...also]=unique.values();
      if (main) chosen.set(id,main);
      alternatives.set(id,also);
    }
    for (const e of links) if (e.other && included.has(e.child) && included.has(e.parent)) {
      add(others,e.parent,e.child);add(others,e.child,e.parent);
    }
    // Retain loops as cross-links. Traverse iteratively even for deep imports.
    const marked=new Set(),cycles=new Set();
    for (const start of included) {
      if (marked.has(start)) continue;
      const path=new Set();
      let id=start;
      while (!marked.has(id) && chosen.has(id)) {
        if (path.has(id)) {
          let cut=id, at=chosen.get(id).parent;
          while (at!==id) {
            if (score(chosen.get(at))<score(chosen.get(cut))) cut=at;
            at=chosen.get(at).parent;
          }
          alternatives.get(cut).push(chosen.get(cut));cycles.add(cut);chosen.delete(cut);
          break;
        }
        path.add(id);id=chosen.get(id).parent;
      }
      for (const p of path) marked.add(p);
    }
    const children=new Map(), roots=[];
    for (const id of included) {
      if (chosen.has(id)) add(children,chosen.get(id).parent,id);
      else roots.push(id);
    }
    function visible(depth, opened=new Set(), closed=new Set()) {
      const rows=[], todo=roots.map(id=>[id,0]).reverse();
      while (todo.length) {
        const [id,level]=todo.pop(), kids=children.get(id)||[];
        const open=!closed.has(id)&&(opened.has(id)||depth==='all'||level<Number(depth));
        rows.push({id,level,open,children:kids.length});
        if (open) for (let i=kids.length-1;i>=0;i--) todo.push([kids[i],level+1]);
      }
      return rows;
    }
    return {included,chosen,alternatives,others,cycles,roots,visible,links};
  }

  function gedcom(rows, model, people) {
    const clean=value=>String(value||'').replace(/[\u0000-\u001f\u007f]+/g,' ').replaceAll('@','@@').trim();
    const keys=new Map(rows.map(({id},i)=>[id,'@I'+(i+1)+'@']));
    const families=[],refs=new Map(),comments=new Map(),byChild=new Map();
    for (const e of model.links) {
      if (!keys.has(e.child)||!keys.has(e.parent)) continue;
      add(byChild,e.child,e);
    }
    // Only unambiguous, documented birth parents can occupy family slots.
    // Check the entire export, including parents shown as cross-links.
    const couples=new Map(),parents=new Map(),pending=new Map(),dependents=new Map();
    for (const id of keys.keys()) {
      const edges=byChild.get(id)||[], pair=[];
      for (const role of ['father','mother']) {
        const candidates=new Set(edges.filter(e=>e.role===role&&e.grade==='documented'&&!e.nonBirth).map(e=>e.parent));
        pair.push(candidates.size===1?[...candidates][0]:null);
      }
      if (pair[0]===pair[1]) pair.fill(null);
      parents.set(id,pair);pending.set(id,pair.filter(Boolean).length);
      for (const p of pair) if (p) add(dependents,p,id);
    }
    const ready=[...keys.keys()].filter(id=>!pending.get(id));
    for (const id of ready) for (const child of dependents.get(id)||[]) {
      pending.set(child,pending.get(child)-1);
      if (!pending.get(child)) ready.push(child);
    }
    for (const [id,pair] of parents) {
      if (pending.get(id)) pair.fill(null);
      const [father,mother]=pair;
      for (const e of byChild.get(id)||[]) {
        if (e.grade==='documented'&&!e.nonBirth&&
            ((e.role==='father'&&e.parent===father)||(e.role==='mother'&&e.parent===mother))) continue;
        const detail=[e.grade,e.pedigree&&e.pedigree!=='birth'?e.pedigree:''].filter(Boolean).join(', ');
        add(comments,id,'1 NOTE '+clean(e.role+' '+people.get(e.parent).label+' ('+detail+')'));
      }
      if (!father&&!mother) continue;
      const k=JSON.stringify(pair);
      if (!couples.has(k)) {
        const f='@F'+(families.length+1)+'@', lines=['0 '+f+' FAM'];
        if (father) lines.push('1 HUSB '+keys.get(father));
        if (mother) lines.push('1 WIFE '+keys.get(mother));
        for (const p of pair) if (p) add(refs,p,'1 FAMS '+f);
        families.push(lines);couples.set(k,{f,lines});
      }
      const {f,lines}=couples.get(k);
      lines.push('1 CHIL '+keys.get(id));add(refs,id,'1 FAMC '+f);
    }
    function life(text,tag,words) {
      if (!words) return;
      const date=clean(words).toUpperCase().replace(/^C\. /,'ABT ').replace(/^BEFORE /,'BEF ').replace(/^AFTER /,'AFT ');
      if (/^(?:(?:BEF|AFT|ABT) )?(?:(?:\d{1,2} )?(?:JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC) )?\d{3,4}$/.test(date)) {
        text.push('1 '+tag,'2 DATE '+date);
      } else text.push('1 NOTE '+(tag==='BIRT'?'Birth':'Death')+' recorded as '+clean(words));
    }
    const text=['0 HEAD','1 SOUR GENEALOGY-WORKBENCH','1 GEDC','2 VERS 5.5.1','2 FORM LINEAGE-LINKED','1 CHAR UTF-8'];
    for (const [id,key] of keys) {
      const p=people.get(id);
      text.push('0 '+key+' INDI','1 NAME '+clean(p.label));
      if (p.sex==='M'||p.sex==='F') text.push('1 SEX '+p.sex);
      life(text,'BIRT',p.birthLabel||p.birth);
      life(text,'DEAT',p.deathLabel||p.death);
      text.push(...(refs.get(id)||[]),...(comments.get(id)||[]));
    }
    return [...text,...families.flat(),'0 TRLR',''].join('\r\n');
  }
  if (typeof module!=='undefined' && module.exports) {
    module.exports={build,gedcom,translate};
    return;
  }


  function mount(box, api) {
    const {node,field,anchor,select,download,pager} = window.GenealogyReader;
    const {records,links,name,relationships,assess,role,save} = api;
    const params=new URLSearchParams(location.search);
    const people=new Map(), lookup=new Map(), edges=[], uncertain=new Set();
    for (const row of records) {
      const p=row.p, id=p.id;
      people.set(id,{id,label:name(p),sex:p.sex,birth:row.birth,death:row.death,birthLabel:row.birthLabel,deathLabel:row.deathLabel,row});
      lookup.set(id,id);
      if (p.external_id) lookup.set(p.external_id,id);
    }
    const ids=new Set(people.keys());
    for (const r of relationships) {
      const relationship=role(r);
      if (!relationship) continue;
      const child=r.subject_id, parent=r.object_id, grade=assess(r).level;
      if (grade==='disproved' || !ids.has(child) || !ids.has(parent)) continue;
      const other=relationship==='partner'||relationship==='sibling';
      if (!other && !['documented','probable'].includes(grade)) uncertain.add(child);
      edges.push({child,parent,grade,role:relationship,other,pedigree:r.pedigree,nonBirth:r.pedigree && r.pedigree!=='birth'});
    }
    const tools=node('div',null,'reader-filters tree-refine');
    const settings=new Map(), defaults=new Map();
    const depth=[['0','None'],['1','1 generation'],['2','2 generations'],['3','3 generations'],
      ['4','4 generations'],['all','All available']];
    function input(key,title,items,initial) {
      const el=items?select(items):node('input');
      el.name=key;
      if (!items) el.type='checkbox';
      settings.set(key,el);
      const fallback=initial??(items?items[0][0]:'');
      defaults.set(key,fallback);
      const stored=params.get(key);
      if (!items) el.checked=truth(stored);
      else el.value=items.some(([v])=>v===stored)?stored:fallback;
      tools.append(field(title,el));
      el.addEventListener('change',()=>{
        if (['treeExpand','treeParent','treeEvidence'].includes(key)) {opened.clear();closed.clear();}
        redraw();
      });
      return el;
    }
    const ancestors=input('treeAncestors','Ancestors',depth);
    const descendants=input('treeDescendants','Descendants',depth);
    const expansion=input('treeExpand','Expand to',depth,matchMedia('(max-width:760px)').matches?'1':'2');
    const evidence=input('treeEvidence','Evidence',[
      ['all','All recorded links'],['supported','Probable or documented'],['documented','Documented only']]);
    const preference=input('treeParent','Display under',[
      ['strongest','Strongest link'],['father','Father first'],['mother','Mother first']]);
    const overlay=input('treeOverlay','Highlight',[
      ['none','No highlighting'],['sourced','Original source'],['unsourced','No original source'],
      ['questions','Open question'],['missing-parent','Missing parent'],['uncertain','Uncertain parent link'],
      ['update','Pending update']]);
    const paths=input('treePaths','Connect matches');
    const compact=input('treeCompact','Compact rows');
    const timeline=input('treeTimeline','Birth years');
    const readIds=key=>new Set((params.get(key)||'').split(',').map(id=>lookup.get(id)).filter(Boolean));
    const opened=readIds('treeExpanded'), closed=readIds('treeCollapsed');
    let focus=lookup.get(params.get('treeFocus'))||'', chosenIds=new Set(), model, rows=[], index=0;
    function button(label,handler,cls) {
      const b=node('button',label,cls);b.type='button';b.onclick=handler;return b;
    }
    const reset=button('Reset tree',()=>{
      for (const [key,el] of settings) {
        if (el.type==='checkbox') el.checked=false;
        else el.value=defaults.get(key);
      }
      focus='';opened.clear();closed.clear();redraw();
    });
    const undo=button('Clear focus',()=>{focus='';redraw();});
    const status=node('p','','lineage-count');status.setAttribute('role','status');
    const notice=node('p',null,'lineage-guide');
    const heading=node('h2','One tree');heading.tabIndex=-1;
    const list=node('ol',null,'lineage');list.setAttribute('role','list');
    const downloads=node('div',null,'lineage-downloads');
    const message=node('p',null,'hint');message.setAttribute('role','status');
    const paging=pager('Tree results',n=>{index=n;paint();heading.focus();});
    tools.append(reset);
    box.append(heading,tools,undo,status,notice,list,paging.element,downloads,message);
    function write(params,active) {
      for (const [key,el] of settings) {
        params.delete(key);
        const value=el.type==='checkbox'?(el.checked?'1':''):el.value;
        if (active && value!==defaults.get(key)) params.set(key,value);
      }
      for (const [key,value] of [['treeFocus',focus],['treeExpanded',[...opened].join(',')],
                                ['treeCollapsed',[...closed].join(',')]]) {
        params.delete(key);
        if (active && value) params.set(key,value);
      }
    }
    function state(id) {
      const r=people.get(id).row;
      const sourced=r.original||r.qualities.has('original');
      return {sourced,unsourced:!sourced,questions:r.p.open_question,
        'missing-parent':r.missingFather||r.missingMother,uncertain:uncertain.has(id),update:r.changes.length>0};
    }
    const highlight=id=>Boolean(state(id)[overlay.value]);
    const pageSize=80;
    const dateLabel=id=>{
      const p=people.get(id);
      return p.birth||p.death?' ('+(p.birthLabel||'?')+'–'+(p.deathLabel||'?')+')':'';
    };
    function paint() {
      list.replaceChildren();
      list.classList.toggle('lineage-small',compact.checked);
      const slice=rows.slice(index*pageSize,(index+1)*pageSize);
      let min=Infinity,max=-Infinity;
      if (timeline.checked) for (const {id} of rows) {
        const y=people.get(id).birth;
        if (y) {min=Math.min(min,y);max=Math.max(max,y);}
      }
      for (const {id,level,open,children} of slice) {
        const p=people.get(id), edge=model.chosen.get(id), item=node('li');
        item.dataset.treePerson=id;item.dataset.level=level;
        item.style.setProperty('--generation',String(Math.min(12,level)));
        if (highlight(id)) item.classList.add('lineage-mark');
        if (children) {
          const toggle=button(open?'−':'+',()=>{
            (open?closed:opened).add(id);(open?opened:closed).delete(id);
            rebuild(false);
            [...list.children].find(li=>li.dataset.treePerson===id)?.querySelector('button')?.focus({preventScroll:true});
          },'lineage-toggle');
          toggle.setAttribute('aria-expanded',String(open));
          toggle.setAttribute('aria-label',(open?'Collapse':'Expand')+' descendants of '+p.label);
          item.append(toggle);
        } else item.append(node('span','·','lineage-leaf'));
        const content=node('div'), title=anchor(links[id],p.label+dateLabel(id));
        content.append(title);
        if (!chosenIds.has(id)) content.append(node('span','Added for context','lineage-context'));
        const note=node('p',null,'meta');
        if (edge) note.append('Generation '+(level+1)+' · '+edge.role+' ',anchor(links[edge.parent],people.get(edge.parent).label),' · '+edge.grade);
        if (children) note.append(edge?' · ':'',children===1?'1 child':children+' children');
        if (highlight(id)) note.append(note.childNodes.length?' · ':'',overlay.selectedOptions[0].textContent);
        if (model.cycles.has(id)) note.append(' · Recorded loop');
        for (const other of model.alternatives.get(id)) note.append(' · Also linked to ',anchor(links[other.parent],people.get(other.parent).label),' ('+other.grade+')');
        if (paths.checked) for (const other of new Set(model.others.get(id))) {
          note.append(' · Linked to ',anchor(links[other],people.get(other).label));
        }
        if (note.childNodes.length) content.append(note);
        if (timeline.checked && p.birth) {
          const marker=node('span',null,'lineage-year');
          marker.style.setProperty('--when',String((p.birth-min)/Math.max(1,max-min)));
          marker.setAttribute('aria-hidden','true');content.append(marker);
        }
        const zoom=button('Focus',()=>{
          focus=id;
          if (ancestors.value==='0'&&descendants.value==='0') ancestors.value=descendants.value='1';
          opened.add(id);closed.delete(id);redraw();undo.focus();
        },'lineage-focus');
        zoom.setAttribute('aria-label','Focus tree on '+p.label);
        item.append(content,zoom);list.append(item);
      }
      paging.update(index,Math.ceil(rows.length/pageSize));
      const label=rows.length>pageSize?' · '+(index*pageSize+1)+'–'+(index*pageSize+slice.length)+' on this page':'';
      status.textContent=chosenIds.size+' matches · '+model.included.size+' in tree · '+rows.length+' expanded'+label+
        (timeline.checked && Number.isFinite(min)?' · Birth years '+min+'–'+max:'');
    }
    function rebuild(first=true) {
      if (first) index=0;
      rows=model.visible(expansion.value,opened,closed);
      index=Math.min(index,Math.max(0,Math.ceil(rows.length/pageSize)-1));
      downloads.hidden=!rows.length;
      notice.textContent=!rows.length?'No matching people. Try a broader search.':
        'Each person appears once. Display order does not decide parentage. A highlighted line can include an uncertain link.'+
        (model.cycles.size?' Some recorded links form a loop and appear as additional links.':'');
      message.textContent='';
      paint();save();
    }
    function redraw() {
      model=build(ids,chosenIds,edges,{focus,paths:paths.checked,ancestors:ancestors.value,descendants:descendants.value,
        parent:preference.value,evidence:evidence.value});
      undo.hidden=!focus;
      if (focus) undo.textContent='Clear focus on '+people.get(focus).label;
      rebuild();
    }
    function show(matches) {
      const next=new Set(matches.map(r=>r.p.id));
      if (model && (chosenIds.size!==next.size||[...next].some(id=>!chosenIds.has(id)))) focus='';
      chosenIds=next;
      redraw();
    }
    function printable() {
      const doc=document.implementation.createHTMLDocument('Family tree');
      doc.documentElement.lang='en';
      const style=doc.createElement('style');
      style.textContent='body{font:16px/1.5 Georgia,serif;color:#243f35;margin:3em}p{break-inside:avoid;border-bottom:1px solid #d6ddce}';
      doc.head.append(style);doc.body.append(node('h1','Family tree'));
      for (const {id,level} of rows) {
        const parent=model.chosen.get(id);
        const line=node('p',people.get(id).label+dateLabel(id)+(parent?' · '+parent.role+' '+people.get(parent.parent).label+' ('+parent.grade+')':''));
        line.style.marginLeft=Math.min(level,12)+'em';
        doc.body.append(line);
      }
      return '<!doctype html>'+doc.documentElement.outerHTML;
    }
    function vector() {
      const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
      svg.setAttribute('viewBox','0 0 1450 '+(40+28*rows.length));
      svg.setAttribute('font-family','Georgia, serif');svg.setAttribute('fill','#243f35');
      rows.forEach(({id,level},i)=>{
        const text=document.createElementNS(svg.namespaceURI,'text'), edge=model.chosen.get(id);
        text.setAttribute('x',20+Math.min(level,20)*22);text.setAttribute('y',32+28*i);
        text.textContent=people.get(id).label+dateLabel(id)+(edge?' · '+edge.grade+' link to '+people.get(edge.parent).label:'');
        svg.append(text);
      });
      return new XMLSerializer().serializeToString(svg);
    }
    downloads.append(button('Copy tree link',async()=>{
      const url=new URL(location.href);write(url.searchParams,true);
      try {await navigator.clipboard.writeText(url.href);message.textContent='Tree link copied.';}
      catch {const text=node('textarea');text.readOnly=true;text.value=url.href;text.setAttribute('aria-label','Tree link');
        message.replaceChildren(text);text.focus();text.select();}
    }),button('Print',()=>window.print()),
    button('GEDCOM',()=>download('family-tree.ged',gedcom(rows,model,people),'text/plain;charset=utf-8')),
    button('HTML',()=>download('family-tree.html',printable(),'text/html;charset=utf-8')),
    button('SVG',()=>download('family-tree.svg',vector(),'image/svg+xml')));
    box.append(node('p','Downloads include expanded rows on all pages. GEDCOM uses typed, documented parent links and keeps other parent links as notes.','meta'));
    return {show,write};
  }
  window.GenealogyCatalogueTree={mount,translate};
})();

/* Atlas research marks depend only on published catalogue facts. */
(() => {
  'use strict';
  const marks=[
    ['researched','Finding or search logged','#2f7d55'],
    ['new','New finding since','#b17402'],
    ['update','Tree update waiting','#2f6db5'],
    ['blocked','Blocked or deferred work','#72767d'],
    ['decide','Needs a decision','#bb3429'],
    ['father-uncertain','Father uncertain','#8a3b6f'],
    ['no-father','No father recorded','#b2472f'],
    ['no-children','No children recorded','#a26b18'],
    ['no-spouse','No spouse recorded','#4f6f8f'],
    ['died-young','Died before 16','#7a5fb0'],
    ['line-placed','Paternal line with a placement','#5b2a86'],
    ['line-gap','Large paternal line without a placement','#c65514'],
    ['hunt','Families to connect (your list)','#b31d54']
  ];

  function analyse({all,children,parents,partners,dna,h}) {
    const lookup=new Map(all.map(n=>[n.id,n]));
    const stats=h.data.site.atlas.research||{}, surname=h.fold(h.data.site.catalogue_surname||'');
    const facts=new Map(), direct=new Map(), groups=new Map();
    const sets=new Map(marks.map(([key])=>[key,new Set()]));
    let newest='';
    for (const n of all) {
      const {id,p}=n, research=stats[id]||{};
      const birth=n.est?null:n.year;
      const death=h.pe(p).filter(e=>e.kind==='death').map(e=>h.year(e.date)).find(y=>y!==null)??null;
      const young=birth!=null&&death!=null&&death>=birth&&death-birth<16;
      const fathers=(parents.get(id)||[]).filter(link=>{
        const kind=link.r.kind.toLowerCase();
        return kind==='father'||(kind!=='mother'&&lookup.get(link.id)?.p.sex==='M');
      });
      const certain=fathers.length===1&&h.firm(fathers[0].r);
      const father=certain?fathers[0]:null;
      if (father && father.r.kind!=='adoptive_parent' && (!father.r.pedigree||father.r.pedigree==='birth')) direct.set(id,father.id);
      const target=!surname||n.surname===surname;
      facts.set(id,{n,birth,death,fathers,target,latest:research.latest});
      if (research.researched) sets.get('researched').add(id);
      if (research.latest && research.latest>newest) newest=research.latest;
      if (p.changes?.length) sets.get('update').add(id);
      if (research.blocked) sets.get('blocked').add(id);
      if (p.open_question||research.decision) sets.get('decide').add(id);
      if (fathers.length && !certain) sets.get('father-uncertain').add(id);
      if (!fathers.length) sets.get('no-father').add(id);
      if (young) sets.get('died-young').add(id);
      if (!young && (birth==null || birth<1920)) {
        if (!children.get(id)?.length) sets.get('no-children').add(id);
        if (!partners.get(id)?.length) sets.get('no-spouse').add(id);
      }
    }
    // Follow a unique documented or probable father. An ambiguous, adoptive
    // or circular chain never transfers a DNA placement to another person.
    const roots=new Map();
    function head(id) {
      const path=new Set();
      let current=id;
      while (direct.has(current) && !roots.has(current) && !path.has(current)) {
        path.add(current);current=direct.get(current);
      }
      const root=path.has(current)?null:roots.has(current)?roots.get(current):current;
      for (const visited of path) roots.set(visited,root);
      return root;
    }
    for (const {n,target} of facts.values()) {
      if (!target||n.p.sex!=='M') continue;
      const root=head(n.id);
      if (!root) continue;
      if (!groups.has(root)) groups.set(root,{root,members:[],placed:dna.has(root)});
      const group=groups.get(root);
      group.members.push(n.id);
      if (dna.has(n.id)) group.placed=true;
    }
    for (const {members,placed} of groups.values()) {
      if (!placed && members.length<10) continue;
      const set=sets.get(placed?'line-placed':'line-gap');
      for (const id of members) set.add(id);
    }
    function since(day) {
      const set=sets.get('new');set.clear();
      for (const [id,f] of facts) if (f.latest && f.latest>=day) set.add(id);
    }
    let start='';
    if (/^\d{4}-\d{2}-\d{2}$/.test(newest)) {
      const end=Date.parse(newest+'T00:00:00Z');
      if (Number.isFinite(end)) start=new Date(end-30*86400000).toISOString().slice(0,10);
    }
    since(start);
    return {sets,facts,groups,start,since};
  }

  function combine(sets,keys,mode) {
    const active=marks.filter(([k])=>keys.has(k));
    if (!active.length) return null;
    const result=new Map();
    for (const [key,,colour] of active) {
      for (const id of sets.get(key)) {
        if (result.has(id)) continue;
        if (mode==='all' && !active.every(([k])=>sets.get(k).has(id))) continue;
        result.set(id,colour);
      }
      if (mode==='all') break;
    }
    return result;
  }
  function csv(rows) {
    const cell=v=>{
      let s=String(v??'');
      if (typeof v==='string'&&/^\s*[=+@-]/.test(s)) s="'"+s;
      return '"'+s.replaceAll('"','""')+'"';
    };
    return rows.map(row=>row.map(cell).join(',')).join('\r\n')+'\r\n';
  }


  // Rank leads for further reading. Scores only determine the order of
  // this shortlist. They never change the family graph or its grades.
  function familyLeads(model,{h,children,parents,partners},descendants) {
    const {facts}=model;
    const counts=descendants([...parents].flatMap(([id,links])=>links.map(link=>[id,link.id])));
    const years=new Map(), heads=[];
    const place=(p,kinds)=>{
      const events=h.pe(p);
      for (const kind of kinds) {
        const event=events.find(e=>e.kind===kind&&h.placeBy.has(e.place_id));
        if (event) return h.placeBy.get(event.place_id);
      }
    };
    const district=p=>{
      if (!p) return '';
      const parts=p.name.split(',').map(s=>s.trim()).filter(Boolean);
      return parts.length>2?h.fold(parts.slice(-2).join(', ')):'';
    };
    function area(f) {
      const birth=place(f.n.p,['birth','baptism','christening']);
      const death=place(f.n.p,['death','burial']);
      const origin=birth||death;
      return {birth,death,origin,region:origin?h.regionOfPlace(origin,''):''};
    }
    for (const f of facts.values()) {
      const {n,birth,death,target,fathers}=f;
      if (!target||!birth||birth>1920||!n.surname) continue;
      if (!fathers.length) heads.push({n,birth,area:area(f),size:counts(n.id)+1});
      if (n.p.sex!=='M') continue;
      if (!years.has(birth)) years.set(birth,[]);
      const dates=(children.get(n.id)||[]).map(link=>facts.get(link.id)?.birth).filter(Boolean);
      years.get(birth).push({n,birth,death,area:area(f),dates});
    }
    function suggest(head) {
      if (head.suggestions) return head.suggestions;
      const list=[];
      const known=new Set([children,partners,parents].flatMap(map=>(map.get(head.n.id)||[]).map(r=>r.id)));
      for (let age=17;age<=55;age++) for (const man of years.get(head.birth-age)||[]) {
        if (man.n.surname!==head.n.surname || known.has(man.n.id) ||
            (man.death && man.death<head.birth-1)) continue;
        const why=[], origin=head.area.origin, nearby=district(origin);
        let rank=0;
        if (origin && [man.area.birth,man.area.death].some(p=>p===origin)) {
          rank+=3;why.push('same place ('+origin.name+')');
        } else if (nearby && [man.area.birth,man.area.death].some(p=>district(p)===nearby)) {
          rank+=3;why.push('same district ('+nearby+')');
        } else if (head.area.region && man.area.region===head.area.region) {
          rank++;why.push('same region ('+head.area.region+')');
        }
        const close=man.dates.filter(year=>Math.abs(year-head.birth)<=12);
        if (close.length) {
          rank+=2;
          const first=Math.min(...close),last=Math.max(...close);
          why.push('children born '+first+(last===first?'':'–'+last));
        }
        if (age>=22&&age<=40) rank++;
        why.push('born '+age+' years earlier');
        if (rank>=3) list.push({id:man.n.id,why:why.join(' · '),rank,age});
      }
      list.sort((a,b)=>b.rank-a.rank||Math.abs(a.age-30)-Math.abs(b.age-30)||a.id.localeCompare(b.id));
      head.suggestions=list.slice(0,3);
      return head.suggestions;
    }
    heads.sort((a,b)=>b.size-a.size||a.birth-b.birth||a.n.id.localeCompare(b.n.id));
    function filter({from,to,region,minimum,only}) {
      return heads.filter(row=>(!from||row.birth>=from)&&(!to||row.birth<=to)&&
        (!region||row.n.country===region)&&row.size>=minimum&&(!only||suggest(row).length));
    }
    return {heads,filter,suggest};
  }

  function leadPanel(context,data,applyMark,closeMarks) {
    const {h,shortcuts,action,closeDirectory,state,hash,selectPerson}=context;
    const {node,field,select,pager,anchor,download}=window.GenealogyReader;
    const panel=node('section',null,'atlas-research atlas-leads');
    panel.hidden=true;panel.id='atlas-leads';
    const title=node('h3');title.tabIndex=-1;title.id='atlas-leads-title';
    panel.setAttribute('aria-labelledby',title.id);
    const help=node('p',null,'meta'), tools=node('div',null,'atlas-mark-actions');
    const region=select([['','All regions'],...[...new Set(context.all.map(n=>n.country))].sort().map(s=>[s,s])]);
    const from=node('input'),to=node('input');
    for (const el of [from,to]) {el.type='number';el.min='1';el.max='1920';}
    const minimum=select([[1,'Any size'],[2,'2+ people'],[5,'5+ people'],[10,'10+ people'],[25,'25+ people'],[50,'50+ people']]);
    const only=node('input');only.type='checkbox';
    const toggle=node('label','Only with people to check');toggle.prepend(only);
    tools.append(field('Country or region',region),field('Earliest birth',from),field('Latest birth',to),
      field('Family size',minimum),toggle);
    const info=node('p',null,'meta');info.setAttribute('role','status');
    const list=node('ol',null,'atlas-lead-list'), pages=pager('Research list pages',draw);
    let leads, type='', results=[], opener;
    const model=()=>leads||=familyLeads(data(),context,window.GenealogyGraph.descendants);
    const label=id=>h.name(h.personBy.get(id));
    const show=action('Mark these on the tree',()=>{
      const key=type==='families'?'hunt':'line-gap';
      if (key==='hunt') state.hunt=inputs();
      close();applyMark(key);
    });
    const save=action('Download CSV',()=>{
      if (type==='families') {
        const rows=[['ID','Name','Born','Place','Family size','Profile',...[1,2,3].flatMap(i=>['Person to check '+i,'ID '+i,'Why '+i])]];
        for (const r of results) {
          const row=[r.n.id,label(r.n.id),r.birth,r.area.origin?.name,r.size,h.links[r.n.id]];
          for (const c of model().suggest(r)) row.push(label(c.id),c.id,c.why);
          while (row.length<rows[0].length) row.push('');
          rows.push(row);
        }
        download('families-to-connect.csv',csv(rows),'text/csv;charset=utf-8');
      } else {
        const rows=[['Earliest person','Name','Born','Region','Men in line','Profile','Member IDs']];
        for (const r of results) {
          const f=data().facts.get(r.root);
          rows.push([r.root,label(r.root),f.birth,f.n.country,r.members.length,h.links[r.root],r.members.join(' | ')]);
        }
        download('paternal-lines.csv',csv(rows),'text/csv;charset=utf-8');
      }
    });
    const actions=node('div',null,'atlas-mark-actions');
    actions.append(show,save,action('Return to atlas',close));
    panel.append(title,help,tools,info,list,pages.element,actions);
    shortcuts.after(panel);
    function inputs() {
      return {region:region.value,from:from.value,to:to.value,minimum:+minimum.value,only:only.checked};
    }
    function setInputs(values) {
      from.value=values.from;to.value=values.to;
      region.value=values.region;minimum.value=String(values.minimum);
      only.checked=values.only;
    }
    function locate(id) {
      const open=action(label(id),()=>{close();selectPerson(id);});
      open.className='atlas-lead-link';
      return open;
    }
    function draw(page=0) {
      list.replaceChildren();
      for (const r of results.slice(page*10,page*10+10)) {
        const li=node('li'), id=type==='families'?r.n.id:r.root;
        const f=data().facts.get(id), name=node('h4');
        name.append(locate(id));li.append(name);
        const n=type==='families'?h.plural(r.size,'person'):r.members.length+' men';
        const place=type==='families'?r.area.origin?.name:f.n.country;
        li.append(node('p',[id,f.birth,place,n].filter(Boolean).join(' · '),'meta'));
        if (type==='families') {
          const checks=model().suggest(r);
          if (!checks.length) li.append(node('p','No person meets the comparison criteria.'));
          for (const c of checks) {
            const p=node('p');
            const address='compare.html?a='+encodeURIComponent(id)+'&b='+encodeURIComponent(c.id);
            p.append(anchor(h.links[c.id],label(c.id)),' · '+c.why);
            if (!h.portable) p.append(' · ',anchor(address,'Compare'));
            li.append(p);
          }
        } else {
          const links=node('p');
          for (const member of r.members.slice(0,6)) {
            if (links.childNodes.length) links.append(' · ');
            links.append(anchor(h.links[member],label(member)));
          }
          li.append(links);
        }
        li.append(anchor(h.links[id],'Read profile →'));
        list.append(li);
      }
      pages.update(page,Math.ceil(results.length/10));
    }
    function filter() {
      const rows=model().filter(inputs());
      results=rows;
      show.disabled=save.disabled=!rows.length;
      info.textContent=rows.length+(rows.length===1?' family':' families')+' · ranked by family size, including each head and their recorded descendants.';
      if (from.value&&to.value&&+from.value>+to.value) info.textContent='The first year is later than the last.';
      draw();
    }
    tools.oninput=filter;
    function close() {
      panel.hidden=true;
      opener?.setAttribute('aria-expanded','false');opener?.focus();
      type='';list.replaceChildren();results=[];
    }
    function open(kind,button) {
      if (type===kind) {close();return;}
      if (type) close();
      closeDirectory(false);closeMarks();
      state.tools=false;context.refresh();
      type=kind;opener=button;
      button.setAttribute('aria-expanded','true');
      panel.hidden=false;tools.hidden=type!=='families';
      title.textContent=button.textContent;
      const target=h.data.site.catalogue_surname;
      if (type==='families') {
        help.textContent='People '+(target?'with the birth surname '+target+' ':'')+'with no recorded father. The shortlist compares men of the same surname born 17–55 years earlier. Shared locations and children of a similar age suggest records to check. These are research leads only.';
        setInputs(state.hunt);filter();
      } else {
        const groups=[...data().groups.values()];
        const placed=groups.filter(r=>r.placed).length;
        results=groups.filter(r=>!r.placed&&r.members.length>=10).sort((a,b)=>b.members.length-a.members.length);
        help.textContent='Men '+(target?'with the birth surname '+target+' ':'')+'grouped under the earliest recorded father. The groups follow single documented or probable father links. A placement describes only the named person.';
        info.textContent=placed+' of '+groups.length+' lines include a public placement. '+results.length+' unplaced lines include at least ten men.';
        show.disabled=save.disabled=!results.length;
        draw();
      }
      title.focus();
    }
    panel.onkeydown=e=>{if (e.key==='Escape'){e.preventDefault();close();}};
    for (const [kind,name] of [['families','Families to connect'],['paternal','Paternal lines without placements']]) {
      const button=action(name,()=>open(kind,button));
      button.setAttribute('aria-expanded','false');button.setAttribute('aria-controls',panel.id);
      shortcuts.append(button);
    }
    if (!state.hunt) {
      setInputs({from:hash.get('leadFrom')??1700,to:hash.get('leadTo')??1900,
        region:hash.get('leadRegion')||'',minimum:hash.get('leadSize')||1,only:hash.get('leadOnly')!=='0'});
      state.hunt=inputs();
    }
    return {
      close(){if(type)close();},
      ids:()=>new Set(model().filter(state.hunt).map(r=>r.n.id)),
      address(params) {
        params.set('leadFrom',state.hunt.from);params.set('leadTo',state.hunt.to);
        if (state.hunt.region) params.set('leadRegion',state.hunt.region);
        if (state.hunt.minimum>1) params.set('leadSize',state.hunt.minimum);
        if (!state.hunt.only) params.set('leadOnly','0');
      }
    };
  }

  function controls(context) {
    const {h,hash,shortcuts,action,state,refresh,show,focus,closeDirectory}=context;
    const {node,select,field,download}=window.GenealogyReader;
    const button=action('Research marks',()=>toggle(panel.hidden));
    const panel=node('section',null,'atlas-research');
    panel.id='atlas-research';
    panel.setAttribute('aria-labelledby','atlas-research-title');
    button.setAttribute('aria-controls',panel.id);
    button.setAttribute('aria-expanded','false');
    shortcuts.append(button);
    shortcuts.after(panel);
    panel.hidden=true;
    const title=node('h3','Research marks');
    title.id='atlas-research-title';title.tabIndex=-1;
    const list=node('div',null,'atlas-mark-options');
    const mode=select([['any','Any selected mark'],['all','All selected marks']]);
    const since=node('input');since.type='date';
    const status=node('p',null,'meta');status.setAttribute('role','status');
    const bar=node('div',null,'atlas-mark-actions');
    const controls=new Map(), counts=new Map();
    let selected=null, model;
    const data=()=>model||=analyse(context);
    state.marks??=(hash.get('marks')||'').split(',').filter(id=>marks.some(([key])=>id===key));
    state.matchMode??=hash.get('match')==='all'?'all':'any';
    if (state.since==null && hash.has('since')) {
      since.value=hash.get('since');
      state.since=since.value;
    }
    function mark(key) {
      context.resetScope();
      state.marks=[key];update();refresh();focus();
    }
    const leads=leadPanel(context,data,mark,()=>{
      if (!panel.hidden) toggle(false);
    });
    function update() {
      if (model||state.marks.length) {
        state.since??=data().start;
        const {sets}=data();
        model.since(state.since);
        if (state.marks.includes('hunt')) sets.set('hunt',leads.ids());
        controls.get('hunt').disabled=!sets.get('hunt').size;
        selected=combine(sets,new Set(state.marks),state.matchMode);
        mode.value=state.matchMode;since.value=state.since;
        for (const [id,input] of controls) {
          input.checked=state.marks.includes(id);
          counts.get(id).textContent=sets.get(id).size.toLocaleString();
        }
      }
    }
    function change() {
      state.marks=[...controls].filter(([,input])=>input.checked).map(([key])=>key);
      state.matchMode=mode.value;state.since=since.value;
      update();refresh();
    }
    for (const [key,label,colour] of marks) {
      const check=node('input');check.type='checkbox';check.value=key;check.name='atlas-mark';
      const tag=node('label'), dot=node('i'), n=node('span');
      dot.style.background=colour;dot.setAttribute('aria-hidden','true');
      check.setAttribute('aria-label',label);check.onchange=change;
      controls.set(key,check);counts.set(key,n);
      tag.append(check,dot,label,n);
      list.append(tag);
    }
    mode.onchange=change;
    since.onchange=()=>{controls.get('new').checked=true;change();};
    const clear=action('Clear marks',()=>{reset();refresh();});
    const exportRows=action('Export marked people',()=>{
      const rows=[['ID','Name','Birth year','Region','Marks','Latest finding','Profile']];
      for (const n of show()) {
        const labels=marks.filter(([key])=>state.marks.includes(key)&&model.sets.get(key).has(n.id))
          .map(([key,label])=>key==='new'?label+' '+state.since:label);
        const f=model.facts.get(n.id);
        rows.push([n.id,h.name(n.p),f.birth,n.country,labels.join(' | '),f.latest,h.links[n.id]]);
      }
      download('marked-people.csv',csv(rows),'text/csv;charset=utf-8');
    });
    const view=action('View on atlas',()=>{toggle(false);focus();});
    bar.append(field('Match',mode),field('Findings since',since),clear,exportRows,view);
    const description=node('p','Counts cover all public people. Marks combine with the current filters. Missing links do not establish that someone had no family. Spouse and child gaps exclude people born from 1920 onwards and those recorded as dying before 16.','meta');
    panel.append(title,description,list,bar,status);
    function toggle(open) {
      if (open) {closeDirectory(false);leads.close();state.tools=false;data();update();}
      button.setAttribute('aria-expanded',String(open));panel.hidden=!open;
      refresh();
      if (open) title.focus();else button.focus();
    }
    panel.onkeydown=e=>{if (e.key==='Escape'){e.preventDefault();toggle(false);}};
    function sync(params) {
      if (state.marks.length) {
        params.set('marks',state.marks.join(','));
        if (state.matchMode==='all') params.set('match','all');
        if (state.marks.includes('new')) params.set('since',state.since);
        if (state.marks.includes('hunt')) leads.address(params);
      }
      const n=show().length;
      status.textContent=selected?h.plural(selected.size,'person')+' matching the marks · '+n+' shown after filters.':'Choose a mark to see the matching people on the atlas.';
      exportRows.disabled=!selected||!n;
      clear.disabled=!selected;
      button.dataset.marked=selected?String(n):'';
    }
    function reset() {
      state.marks=[];state.matchMode='any';
      update();
    }
    update();
    function closePanels(){
      leads.close();
      if (!panel.hidden) toggle(false);
    }
    return {closePanels,allows:id=>!selected||selected.has(id),colour:id=>selected?.get(id),sync,reset,update,
      legend:()=>selected?marks.filter(([key])=>state.marks.includes(key)).map(([key,label,colour])=>
        [label,model.sets.get(key).size,colour]):null};
  }

  const api={analyse,combine,csv,familyLeads,controls};
  if (typeof module!=='undefined'&&module.exports) module.exports=api;
  else window.GenealogyAtlasResearch=api;
})();

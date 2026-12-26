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
    ['line-gap','Large paternal line without a placement','#c65514']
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
    function update() {
      if (model||state.marks.length) {
        state.since??=data().start;
        const {sets}=data();
        model.since(state.since);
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
      if (open) {closeDirectory(false);state.tools=false;data();update();}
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
    return {allows:id=>!selected||selected.has(id),colour:id=>selected?.get(id),sync,reset,update,
      legend:()=>selected?marks.filter(([key])=>state.marks.includes(key)).map(([key,label,colour])=>
        [label,model.sets.get(key).size,colour]):null};
  }

  const api={analyse,combine,csv,controls};
  if (typeof module!=='undefined'&&module.exports) module.exports=api;
  else window.GenealogyAtlasResearch=api;
})();

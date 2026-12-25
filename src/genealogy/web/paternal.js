/* Public branch histories and published research. No test files or marker calls. */
(() => {
  'use strict';
  const root = document.querySelector('.line-reader');
  if (!root || !window.GenealogyLines || !window.GENEALOGY_PATERNAL) return;
  const {node, anchor, field, select, saveQuery, download, fold, pager} = window.GenealogyReader;
  const {branches, branchById, lines, chain, placements, downloadCSV} = window.GenealogyLines;
  const {studies, parents} = window.GENEALOGY_PATERNAL;
  const query = new URLSearchParams(location.search);
  const get = name => root.querySelector('[data-line-'+name+']');
  const children = new Map();
  const beneath = new Map();
  for (const b of branches) {
    if (!children.has(b.parent)) children.set(b.parent, []);
    children.get(b.parent).push(b);
  }
  for (const b of branches.slice().reverse()) {
    const count = (children.get(b.id) || []).reduce((sum,c)=>sum+beneath.get(c.id),b.people.length);
    beneath.set(b.id, count);
  }
  const linkToPair = (a,b) => anchor('ydna.html?'+new URLSearchParams({a,b})+'#compare','Compare');
  function choose(options, key, fallback) {
    const input = select(options);
    const value = query.get(key) ?? fallback;
    if (options.some(([id])=>id===value)) input.value = value;
    return input;
  }
  function table(caption, headings, rows) {
    const wrap = node('div',null,'line-table');
    const sheet = node('table');
    sheet.append(node('caption', caption));
    const header = sheet.createTHead().insertRow();
    for (const title of headings) {
      const th = node('th',title); th.scope='col'; header.append(th);
    }
    const body = sheet.createTBody();
    for (const row of rows) {
      const tr = body.insertRow();
      row.forEach((value,i)=>{
        const cell = node(i===0?'th':'td');
        if (!i) cell.scope = 'row';
        if (value != null) cell.append(value);
        tr.append(cell);
      });
    }
    wrap.append(sheet);
    wrap.tabIndex=0;
    wrap.setAttribute('role','region');
    wrap.setAttribute('aria-label',caption);
    return wrap;
  }
  function links(references) {
    const box = node('div',null,'reader-links');
    for (const [url,label] of references) box.append(anchor(url,label));
    return box;
  }
  function downloadBundle() {
    download('paternal-research.json',JSON.stringify({
      scope:'Published branches and family records. A branch name does not establish a personal identity.',
      branches, studies, parents,
    }, null, 2));
  }
  function story() {
    const area = get('overview');
    for (const b of branches.filter(b=>!branchById.has(b.parent)).slice(0,10)) {
      const article = node('article',null,'line-root');
      const h = node('h3');
      h.append(anchor(b.url,b.name));
      article.append(node('p',b.date || 'Date unknown','eyebrow'), h);
      if (b.note) article.append(node('p',b.note));
      const n = beneath.get(b.id);
      article.append(node('p',n+' documentary placement'+(n===1?'':'s')+' in this line.'),
        anchor('ydna.html?branch='+encodeURIComponent(b.id)+'#roots','Find the people →'));
      area.append(article);
    }
  }
  function tree() {
    const box = get('tree');
    const branch = choose(branches.map(b=>[b.id,b.name]),'focus');
    const bar = node('div',null,'reader-filters');
    const up = node('button','Parent branch');
    const path = node('ol',null,'line-path');
    const detail = node('article',null,'line-detail');
    bar.append(field('Explore a branch',branch),up);
    box.append(bar,path,detail);
    function jump(b) {branch.value=b.id; draw(true);}
    function branchButton(b) {
      const btn = node('button',b.name);
      btn.onclick = ()=>jump(b);
      return btn;
    }
    function draw(save) {
      const b = branchById.get(branch.value);
      up.disabled = !branchById.has(b.parent);
      up.onclick = ()=>jump(branchById.get(b.parent));
      path.replaceChildren(...chain(b.id).reverse().map(c=>{
        const li=node('li');
        li.append(c===b ? node('strong',b.name) : branchButton(c));
        return li;
      }));
      const heading = node('h3');
      heading.append(anchor(b.url,b.name),' · ',b.date || 'Date unknown');
      detail.replaceChildren(heading);
      if (b.note) detail.append(node('p',b.note));
      detail.append(node('p',b.people.length+' direct placements · '+beneath.get(b.id)+' including later branches'));
      const later = children.get(b.id) || [];
      if (later.length) detail.append(table('Next branches',['Branch','Reported date','Placements below','Compare'],
        later.map(c=>[branchButton(c),c.date||'Unknown',beneath.get(c.id),linkToPair(b.id,c.id)])));
      else detail.append(node('p','This is the end of a line in the published model.'));
      if (save) saveQuery({focus:b.id});
    }
    branch.onchange=()=>draw(true);
    draw(false);
    audit();
  }
  function audit() {
    if (!lines.length) return;
    const next = new Map();
    for (const row of parents) {
      if (!next.has(row.child)) next.set(row.child,[]);
      next.get(row.child).push(row);
    }
    const control = choose(lines.map(r=>[r.id,r.name+' · '+r.branch.name]),'audit',
      lines.find(r=>next.has(r.id))?.id);
    const list = node('div');
    get('audit').append(node('h3','Check the recorded fathers'),field('Starting person',control),list);
    function draw(save) {
      const seen = new Set(), queue = [control.value], results = [];
      const names = new Map([[control.value, lines.find(r=>r.id===control.value).name]]);
      for (let i=0;i<queue.length;i++) {
        const child=queue[i];
        if (seen.has(child)) continue;
        seen.add(child);
        const links = next.get(child)||[];
        for (const row of links) {
          names.set(row.parent,row.name);
          queue.push(row.parent);
          results.push([names.get(child),anchor(row.profile,row.name),anchor(row.relationship,row.assessment),
            links.length>1 ? 'Alternative links recorded' : (placements.get(row.parent)?.name || 'No direct placement')]);
        }
      }
      list.replaceChildren(results.length ? table('Parent links in the public record',
        ['Child','Recorded father','Assessment','Placement or question'],results) :
        node('p','No public father link is recorded for this person.'));
      if (save) saveQuery({audit:control.value});
    }
    control.onchange=()=>draw(true);
    draw(false);
  }

  function matrix() {
    const container=get('matrix');
    const first = choose(branches.map(b=>[b.id,b.name]),'matrix');
    const bar = node('div',null,'reader-filters');
    const button=node('button','Download matrix CSV');
    const grid = node('div');
    const count = node('p',null,'meta');
    const limit=12;
    const pages = pager('Branch matrix',page=>{first.value=branches[page*limit].id;draw(true);});
    bar.append(field('Start with branch',first),button);
    container.append(bar,count,grid,pages.element);
    function draw(save) {
      const start = branches.findIndex(b=>b.id===first.value);
      const group = branches.slice(start,start+limit);
      const paths = group.map(b=>chain(b.id));
      const cells = paths.map(path=>{
        const position=new Map(path.map((b,i)=>[b,i]));
        return paths.map(other=>{
          const idx=other.findIndex(b=>position.has(b));
          return idx===-1 ? null : position.get(other[idx])+idx;
        });
      });
      const heads = ['Branch',...group.map(b=>b.name)];
      count.textContent = 'Branches '+(start+1)+'–'+(start+group.length)+' of '+branches.length+
        '. Select a count to compare the pair. A dash marks separate roots.';
      grid.replaceChildren(table('Branch links between selected lines',heads,group.map((b,i)=>[
        anchor(b.url,b.name), ...cells[i].map((n,j)=>{
          if (i===j) return '0';
          const link = linkToPair(b.id,group[j].id);
          link.textContent = n===null?'—':String(n);
          link.setAttribute('aria-label','Compare '+b.name+' and '+group[j].name+
            (n===null?' · separate roots':' · '+n+' links'));
          return link;
        }),
      ])));
      pages.update(Math.floor(start/limit),Math.ceil(branches.length/limit));
      button.onclick = ()=>downloadCSV('branch-steps',[heads,...cells.map((row,i)=>[group[i].name,...row])]);
      if (save) saveQuery({matrix:first.value});
    }
    first.onchange=()=>draw(true);
    draw(false);
  }
  function forks() {
    const box=get('forks');
    const forks=branches.filter(b=>children.get(b.id)?.length>1);
    if (!forks.length) {
      box.append(node('p','This model has no branch with two published child lines.'));
      return;
    }
    const control = choose(forks.map(b=>[b.id,b.name]),'split');
    const detail = node('div');
    box.append(field('Parent of the split',control),detail);
    function draw(save) {
      const branch = branchById.get(control.value);
      const later=children.get(branch.id);
      detail.replaceChildren(table('Lines below '+branch.name,['Branch','Reported date','People below','Interpretation'],
        later.map(b=>[anchor(b.url,b.name), b.date||'Unknown',beneath.get(b.id),b.note||'No published note'])));
      const links=node('p',null,'reader-links');
      for (let i=1;i<later.length;i++) {
        const pair = linkToPair(later[0].id,later[i].id);
        pair.textContent='Compare '+later[0].name+' and '+later[i].name;
        links.append(pair);
      }
      detail.append(links);
      if (save) saveQuery({split:branch.id});
    }
    control.onchange=()=>draw(true);
    draw(false);
  }
  function readings(chapter) {
    const box = get('readings="'+chapter+'"');
    const entries = studies.filter(s=>s.chapter===chapter);
    for (const study of entries) {
      const h = node('h3'), article = node('article',null,'line-study');
      h.append(anchor(study.url,study.title));
      article.append(node('p',[study.status,study.updated_on].filter(Boolean).join(' · '),'eyebrow'),h);
      if (study.summary) article.append(node('p',study.summary));
      if (study.rationale) article.append(node('p',study.rationale));
      if (study.conclusion) article.append(node('h4','Author’s conclusion'),node('p',study.conclusion));
      if (study.references.length) article.append(links(study.references.map(r=>[r.url,r.label])));
      box.append(article);
    }
  }
  function models() {
    const box=get('models');
    const models = studies.filter(s=>s.groups.length);
    if (!models.length) {
      box.append(node('p','No study in this edition proposes group placements.'),
        anchor('branch-priorities.html','Check the placement gaps →'));
      return;
    }
    const choice = choose(models.map(s=>[s.url,s.title]),'model');
    const detail = node('div');
    box.append(field('Placement study',choice),detail);
    function draw(save) {
      const study=models.find(s=>s.url===choice.value);
      const names=new Map(study.groups.map(g=>[g.id,g.title]));
      detail.replaceChildren(table('Groups in the study',['Group','People','Note'],
        study.groups.map(g=>[g.title,links(g.members),g.note||''])));
      if (study.links.length) detail.append(table('Proposed connections',['First group','Second group','Status','Reason','Evidence'],
        study.links.map(edge=>[names.get(edge.from),names.get(edge.to),edge.status,edge.note,links(edge.evidence)])));
      detail.append(anchor(study.url,'Read the study →'));
      if (save) saveQuery({model:choice.value});
    }
    choice.onchange=()=>draw(true);
    draw(false);
  }
  function goals() {
    const choices=[['','All questions'],['placement','Find a documentary placement'],
      ['notes','Check an attachment'],['records','Inspect the next record']];
    const goal = choose(choices,'goal');
    const questions=[
      ...branches.filter(b=>!b.people.length).map(b=>['placement',b.name,b.url,'Find records for this branch.']),
      ...lines.filter(r=>!r.note).map(r=>['notes',r.name,r.url,'Check the attachment to '+r.branch.name+'.']),
      ...studies.flatMap(s=>s.next_records.map(next=>['records',s.title,s.url,next])),
    ];
    const area=node('div'), status=node('p');
    status.setAttribute('role','status');
    let selected = [];
    const nav = pager('Research questions',render);
    const button=node('button','Download priorities CSV');
    button.onclick=()=>downloadCSV('research-priorities',[['goal','subject','url','question'],...selected]);
    get('goals').append(field('Research goal',goal),status,area,nav.element,button);
    function render(n) {
      area.replaceChildren(...selected.slice(n*25,n*25+25).map(([,label,url,question])=>{
        const action=node('article',null,'line-study');
        action.append(anchor(url,label),node('p',question));
        return action;
      }));
      nav.update(n,Math.ceil(selected.length/25));
    }
    function draw(save) {
      selected=questions.filter(([kind])=>!goal.value||kind===goal.value);
      status.textContent=selected.length ? selected.length+' leads' : 'No open leads for this selection.';
      button.disabled=!selected.length;
      render(0);
      if (save) saveQuery({goal:goal.value});
    }
    goal.onchange=()=>draw(true);
    draw(false);
  }
  function sources() {
    const box=get('sources');
    const exportData=node('button','Export source-labelled research');
    exportData.onclick=downloadBundle;
    if (studies.length) box.append(table('Published interpretations',['Study','Status','Updated','Source material'],
      studies.map(s=>[anchor(s.url,s.title),s.status,s.updated_on||'Undated',links(s.references.map(r=>[r.url,r.label]))])));
    box.append(exportData);
  }

  const init = {overview:story, 'mutation-tree':tree, 'str-network':matrix,
    'snp-splits':forks, 'sapp-model':models, 'next-steps':goals, sources};
  const visited = new Set();
  const chapters = [...root.querySelectorAll('.line-chapter')];
  const nav = [...root.querySelectorAll('.line-nav a')];
  function show(move) {
    const active = chapters.find(c=>'#'+c.id===location.hash) || chapters[0];
    if (!visited.has(active.id)) {
      init[active.id]?.();
      readings(active.id);
      visited.add(active.id);
    }
    for (const c of chapters) c.hidden=c!==active;
    for (const a of nav) {
      if (a.hash==='#'+active.id) a.setAttribute('aria-current','location');
      else a.removeAttribute('aria-current');
    }
    if (move) {
      active.tabIndex=-1;
      active.focus({preventScroll:true});
      root.querySelector('.line-nav').scrollIntoView({block:'start'});
    }
  }
  show(false);
  window.addEventListener('hashchange',()=>show(true));
})();

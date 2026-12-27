/* Public branch histories and published research. No test files or marker calls. */
(() => {
  'use strict';
  const root = document.querySelector('.line-reader');
  if (!root || !window.GenealogyLines || !window.GENEALOGY_PATERNAL) return;
  const {node, anchor, field, select, saveQuery, download, fold, pager} = window.GenealogyReader;
  const {branches, branchById, lines, chain, placements, downloadCSV} = window.GenealogyLines;
  const {studies, parents} = window.GENEALOGY_PATERNAL;
  const query = new URLSearchParams(location.search);
  const {storage}=window.GenealogyReader;
  const {panels,forest}=window.GenealogyDistances;
  const measurements=panels(studies);
  const continuous=root.classList.contains('line-continuous');
  const themeKey=continuous?'paternal-evidence-theme':'paternal-theme';
  const toggle=root.querySelector('[data-line-switch]');
  const destination=toggle.getAttribute('href');
  function preserve(){
    toggle.href=destination+location.search+location.hash;
  }
  for(const event of ['focus','pointerdown','click','contextmenu']) toggle.addEventListener(event,preserve);
  preserve();
  const theme=node('button');theme.type='button';
  root.querySelector('.line-bar').append(theme);
  function applyTheme(dark) {
    root.classList.toggle('line-dark',dark);
    if(continuous)document.body.classList.toggle('evidence-dark',dark);
    theme.textContent=dark?'Light theme':'Dark theme';
    theme.setAttribute('aria-label','Switch to '+theme.textContent.toLowerCase());
  }
  applyTheme(storage.get(themeKey,continuous?'dark':'light')==='dark');
  theme.onclick=()=>{
    const dark=!root.classList.contains('line-dark');applyTheme(dark);
    storage.set(themeKey,dark?'dark':'light');
  };
  function copyAction(container,title,content) {
    const button=node('button',title), status=node('div');
    button.type='button';status.setAttribute('role','status');
    button.onclick=async()=>{
      const text=content();
      try {await navigator.clipboard.writeText(text);status.textContent='Copied.';}
      catch {
        const area=node('textarea');area.value=text;area.readOnly=true;area.rows=6;
        status.replaceChildren(field('Select and copy the text',area));area.select();
      }
    };
    container.append(button,status);return button;
  }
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
  // Public branches are in depth-first order. Keep a large model navigable with
  // its path and immediate children instead of drawing thousands of controls.
  function cladeDiagram(track,jump){
    if(!branches.length||branches.length>32)return null;
    const tree=node('div',null,'clade-tree'),rows=new Map(),buttons=new Map();
    const w=138,h=68,step=170;
    let leaves=0;
    for(const b of branches)if(!children.has(b.id)){
      rows.set(b.id,leaves+.5);leaves++;
    }
    for(const b of branches.slice().reverse()){
      const below=children.get(b.id);
      if(below)rows.set(b.id,(rows.get(below[0].id)+rows.get(below.at(-1).id))/2);
    }
    tree.style.width=(Math.max(...branches.map(b=>b.depth))*step+w)+'px';
    tree.style.height=leaves*h+'px';
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
    svg.setAttribute('aria-hidden','true');
    tree.append(svg);
    for(const b of branches){
      const x=b.depth*step,y=rows.get(b.id)*h;
      if(rows.has(b.parent)){
        const path=document.createElementNS(svg.namespaceURI,'path');
        path.setAttribute('d',`M${x-step+w},${rows.get(b.parent)*h}h${(step-w)/2}V${y}H${x}`);
        svg.append(path);
      }
      const button=node('button');button.type='button';
      button.append(node('strong',b.name),node('small',b.date||'Date unknown'));
      button.title=[b.name,b.date].filter(Boolean).join(' · ');
      button.style.left=x+'px';button.style.top=y+'px';button.style.width=w+'px';
      button.onclick=()=>jump(b);tree.append(button);buttons.set(b.id,button);
    }
    track.classList.add('clade-diagram');
    track.setAttribute('aria-label','Published paternal branches');
    track.tabIndex=0;track.append(tree);
    return row=>{
      for(const [id,button] of buttons){
        const selected=id===row?.id;
        button.setAttribute('aria-pressed',String(selected));
        if(selected)button.setAttribute('aria-current','step');
        else button.removeAttribute('aria-current');
      }
      const active=buttons.get(row?.id);
      if(!active)return;
      track.scrollLeft=active.offsetLeft-(track.clientWidth-w)/2;
      track.scrollTop=active.offsetTop-track.clientHeight/2;
    };
  }

  function branchEvidence() {
    const box=get('clades');
    const key=query.get('clade')||'';
    const alias=key&&branches.filter(b=>fold(b.name)===fold(key)||
      b.url.split('/').at(-1).replace(/\.html$/,'')===key.toLowerCase());
    const initial=branchById.get(key)||(alias?.length===1&&alias[0]);
    const menu=select([['','Choose a branch'],...branches.map(b=>[b.id,b.name])]);
    const controls=node('div',null,'reader-filters');
    const back=node('button','Parent branch'),next=node('button','First child');
    const track=node('nav',null,'clade-track'),body=node('div',null,'clade-summary');
    track.setAttribute('aria-label','Parent branches and immediate children');
    const current=node('p',null,'reader-count');current.setAttribute('role','status');
    controls.append(field('Select a reported branch',menu),back,next);
    box.append(track,controls,current,body);box.hidden=false;
    const diagram=cladeDiagram(track,b=>show(b,true));
    // Each subtree occupies one contiguous interval. Page through it without
    // copying the same people onto each of their ancestral branches.
    const ordered=[],offset=new Map();
    for(const branch of branches){
      offset.set(branch.id,ordered.length);
      for(const person of branch.people)ordered.push(person);
    }
    function documentaryLines(area,row){
      const start=offset.get(row.id),total=beneath.get(row.id),size=8;
      const list=node('div',null,'clade-placements');
      const nav=pager('Documentary lines',page=>{render(page);list.querySelector('summary')?.focus();});
      if(!total){
        area.append(node('p','No person is placed on this branch or the branches below it.','meta'));return;
      }
      function render(page){
        const first=page*size;
        list.replaceChildren();
        for(const [pid,label,url,reason,,places] of ordered.slice(start+first,start+Math.min(total,first+size))){
          const branch=placements.get(pid),card=node('details'),title=node('summary',label);
          title.append(node('span',branch.name,'clade-origin'));
          card.append(title,node('p',branch===row?'Direct placement':'Downstream placement','meta'));
          if(reason)card.append(node('p',reason));
          if(places)card.append(node('p',places,'meta'));
          card.append(links([[url,'Read the profile'],[branch.url,branch.name]]));
          list.append(card);
        }
        nav.update(page,Math.ceil(total/size));
      }
      area.append(list,nav.element);render(0);
    }
    function interpretation(area,row){
      area.append(node('p','03 · Historical interpretation','eyebrow'),node('h3','What the studies say'));
      if(row.note)area.append(node('p',row.note));
      const targets=new Set([row.url,...row.people.map(p=>p[2])]);
      const relevant=studies.filter(s=>s.references.some(r=>targets.has(r.url)));
      for(const point of row.anchors||[]){
        const item=node('p','Place study · ');
        item.append(anchor(point.url,point.place));
        if(point.summary)item.append(' · '+point.summary);
        area.append(item);
      }
      for(const paper of relevant){
        const card=node('details');
        card.append(node('summary',paper.title),node('p',[paper.status,paper.updated_on].filter(Boolean).join(' · '),'meta'));
        for(const text of [paper.summary,paper.rationale,paper.conclusion])if(text)card.append(node('p',text));
        if(paper.limitations)card.append(node('p',paper.limitations,'line-limit'));
        if(paper.next_records.length){
          const next=node('ul');
          for(const item of paper.next_records)next.append(node('li',item));
          card.append(node('h4','What to check next'),next);
        }
        card.append(anchor(paper.url,'Read the study →'));
        area.append(card);
      }
      if(!row.note&&!row.anchors?.length&&!relevant.length){
        area.append(node('p','No published interpretation is linked to this branch or its direct placements.','meta'));
      }
    }
    function jump(row,active){
      const button=node('button',row.name);
      button.type='button';
      if(row===active)button.setAttribute('aria-current','step');
      button.onclick=()=>{show(row,true);track.querySelector('[aria-current]')?.focus();};
      return button;
    }
    function show(row,save){
      menu.value=row?.id||'';
      if(save)saveQuery({clade:menu.value});
      if(diagram)diagram(row);else track.replaceChildren();
      body.replaceChildren();
      const parent=branchById.get(row?.parent),lower=children.get(row?.id)||[];
      back.disabled=!parent;next.disabled=!lower.length;
      back.onclick=()=>{if(parent)show(parent,true);};
      next.onclick=()=>{if(lower.length)show(lower[0],true);};
      if(!row){
        current.textContent=key&&!save?'The requested branch is missing or ambiguous in this publication.':'Choose a branch to read the evidence.';
        return;
      }
      const n=beneath.get(row.id);
      const direct=row.people.length;
      current.textContent=row.name+' · '+direct+' direct placement'+(direct===1?'':'s')+' · '+n+' including branches below';
      if(!diagram){
        const path=node('div'),fork=node('div');
        for(const b of chain(row.id).reverse()){
          if(path.childNodes.length)path.append(node('span','→'));
          path.append(jump(b,row));
        }
        track.append(path);
        if(lower.length){
          fork.append(node('span','Branches below'));
          for(const b of lower)fork.append(jump(b,row));
          track.append(fork);
        }
      }
      const left=node('div'),right=node('div');
      const heading=node('h3');heading.append(anchor(row.url,row.name));
      left.append(node('p','02 · Documentary lines','eyebrow'),heading);
      if(row.date)left.append(node('p',row.date,'clade-date'));
      documentaryLines(left,row);
      left.append(links([
        ['paternal-timeline.html?branch='+encodeURIComponent(row.id),'Trace the timeline'],
        ['ydna.html?focus='+encodeURIComponent(row.id)+'#mutation-tree','See the tree'],
        ['ydna.html?branch='+encodeURIComponent(row.id)+'#roots','Explore placements'],
      ]));
      if(parent||lower.length)left.append(linkToPair(row.id,(parent||lower[0]).id));
      interpretation(right,row);
      body.append(left,right);
    }
    menu.onchange=()=>show(branchById.get(menu.value),true);
    show(key?initial:branches[0],false);
  }
  function documentaryRegister() {
    const box=get('register');
    if(!box)return;
    const entries=window.GENEALOGY_PATERNAL.findings;
    const pageSize=12;
    const search=node('input'), count=node('p',null,'reader-count'), area=node('div');
    search.type='search';
    search.value=query.get('findingSearch')||'';
    count.setAttribute('role','status');
    const nav=pager('Documentary findings',render);
    const controls=node('div',null,'reader-filters');
    controls.append(field('Find a person, study or finding',search),count);
    box.append(controls,area,nav.element);
    let selected;
    function render(n){
      const page=selected.slice(n*pageSize,(n+1)*pageSize);
      area.replaceChildren();
      if(page.length)area.append(table('Findings linked to paternal studies',
        ['Recorded','People and studies','Finding','Limits'],page.map(row=>{
          const date=node('div',row.date||'Undated');
          date.append(node('small',row.status));
          const limits=node('div',row.limits||'');
          for(const [url,note] of row.study_limits){
            const line=node('p');
            line.append(anchor(url,'Study'), ' · '+note);
            limits.append(line);
          }
          if(!limits.textContent)limits.textContent='No limits stated.';
          return [date,links([...row.people,...row.studies]),anchor(row.url,row.finding),limits];
        })));
      nav.update(n,Math.ceil(selected.length/pageSize));
    }
    function filter(save){
      const terms=fold(search.value).trim().split(/\s+/).filter(Boolean);
      selected=terms.length?entries.filter(row=>{
        const key=fold([row.date,row.status,row.finding,row.limits,
          ...[...row.people,...row.studies,...row.study_limits].map(([,label])=>label)].join(' '));
        return terms.every(term=>key.includes(term));
      }):entries;
      count.textContent=selected.length+' of '+entries.length+(entries.length===1?' finding':' findings');
      if(save)saveQuery({findingSearch:search.value});
      render(0);
    }
    search.oninput=()=>filter(true);
    filter(false);
    if(search.value)box.closest('details').open=true;
  }
  function story() {
    documentaryRegister();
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
  function origins() {
    const box=root.querySelector('[data-branch-history]');
    const branch=choose(branches.map(r=>[r.id,r.name]),'stage',branches.reduce((a,b)=>a.depth>=b.depth?a:b).id);
    const sequence=node('ol',null,'branch-sequence');
    const more=anchor('paternal-timeline.html','Open the full timeline →');
    const deep=node('button');deep.type='button';
    const controls=node('div',null,'reader-filters');
    let full=query.get('ancestry')==='all';
    controls.append(field('Trace one branch',branch),deep,more);box.append(controls,sequence);
    function draw(save) {
      const path=chain(branch.value).reverse();
      deep.hidden=path.length<=2;deep.textContent=full?'Show recent branches':'Show deep ancestry';
      deep.setAttribute('aria-expanded',String(full));
      more.href='paternal-timeline.html?'+new URLSearchParams({branch:branch.value,...(full?{ancestry:'all'}:{})});
      sequence.replaceChildren(...(full?path:path.slice(-2)).map(r=>{
        const li=node('li');li.append(node('strong',r.date||'Date unknown'),anchor(r.url,r.name));
        if (r.note) li.append(node('p',r.note));
        for (const point of r.anchors||[]) {
          const context=node('p','Geographic context · ');context.append(anchor(point.url,point.place));
          if (point.latitude!=null&&point.longitude!=null) context.append(' · ',anchor('advanced-map.html?timeline=1','View map'));
          li.append(context);
        }
        for (const [,name,url] of r.people) li.append(anchor(url,name,'placement-link'));
        return li;
      }));
      if (save) saveQuery({stage:branch.value,ancestry:full?'all':''});
    }
    deep.onclick=()=>{full=!full;draw(true);};branch.onchange=()=>draw(true);draw(false);
  }
  // The chart is one neighbourhood of a possibly very large published tree.
  // Edge positions and buttons use the same grid, including partial last pages.
  function branchChart(jump) {
    const box=node('figure',null,'line-structure');
    const caption=node('figcaption'),controls=node('div',null,'reader-links');
    const pane=node('div',null,'line-chart-scroll'),diagram=node('div',null,'line-chart');
    pane.tabIndex=0;pane.setAttribute('role','region');pane.setAttribute('aria-label','Branch diagram');
    const previous=node('button','Earlier branches'),next=node('button','More branches');
    pane.append(diagram);controls.append(previous,next);box.append(caption,pane,controls);
    function draw(branch,start=0) {
      const parent=branchById.get(branch.parent),all=children.get(branch.id)||[];
      const limit=6,group=all.slice(start,start+limit);
      const column=parent?1:0,rows=group.length||1;
      const w=196,h=86,gap=50,step=w+gap,height=rows*h;
      const width=(column+(group.length?1:0))*step+w;
      caption.textContent=branch.name+' · '+(group.length?
        'Showing '+(start+1)+'–'+(start+group.length)+' of '+all.length+' child branches':'No published child branches');
      controls.hidden=all.length<=limit;
      previous.disabled=!start;next.disabled=start+group.length>=all.length;
      previous.onclick=()=>{draw(branch,start-limit);(previous.disabled?next:previous).focus();};
      next.onclick=()=>{draw(branch,start+limit);(next.disabled?previous:next).focus();};
      diagram.style.width=width+'px';diagram.style.height=height+'px';
      const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
      svg.setAttribute('viewBox',`0 0 ${width} ${height}`);svg.setAttribute('aria-hidden','true');
      diagram.replaceChildren(svg);
      function tile(b,x,y,relation) {
        const active=b===branch;
        const item=active?anchor(b.url,''):node('button');
        if(active)item.setAttribute('aria-current','true');
        else {
          item.type='button';
          item.onclick=()=>{jump(b);diagram.querySelector('[aria-current]').focus({preventScroll:true});};
        }
        item.title=b.name;
        item.append(node('small',relation),node('strong',b.name),node('small',b.date||'Date unknown'));
        item.style.left=x+'px';item.style.top=(y-h/2+4)+'px';
        item.style.width=w+'px';item.style.height=(h-8)+'px';diagram.append(item);
      }
      function connect(x,y) {
        const path=document.createElementNS(svg.namespaceURI,'path');
        path.setAttribute('d',`M${x},${height/2}H${x+gap/2}V${y}H${x+gap}`);
        svg.append(path);
      }
      if (parent){tile(parent,0,height/2,'Parent');connect(w,height/2);}
      tile(branch,column*step,height/2,'Selected branch');
      group.forEach((b,i)=>{
        const y=(i+.5)*h;
        tile(b,(column+1)*step,y,'Child branch');connect(column*step+w,y);
      });
      pane.scrollLeft=Math.max(0,column*step-12);
    }
    return {box,draw};
  }

  function tree() {
    const box = get('tree');
    const branch = choose(branches.map(b=>[b.id,b.name]),'focus');
    const bar = node('div',null,'reader-filters');
    const up = node('button','Parent branch');
    const path = node('ol',null,'line-path');
    const detail = node('article',null,'line-detail');
    const back=node('button','Previous branch'), next=node('button','Next branch');
    back.disabled=next.disabled=branches.length<2;
    back.onclick=()=>jump(branches[(branch.selectedIndex+branches.length-1)%branches.length]);
    next.onclick=()=>jump(branches[(branch.selectedIndex+1)%branches.length]);
    bar.append(field('Explore a branch',branch),up,back,next);
    const chart=branchChart(jump);
    box.append(bar,path,chart.box,detail);
    function jump(b) {branch.value=b.id; draw(true);}
    function branchButton(b) {
      const btn = node('button',b.name);
      btn.onclick = ()=>jump(b);
      return btn;
    }
    function draw(save) {
      const b = branchById.get(branch.value);
      chart.draw(b);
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
    if (lines.length) structureMode(box,get('audit'));
  }
  function structureMode(tree,pedigree) {
    const menu=node('div',null,'line-structure-mode');
    menu.setAttribute('role','group');menu.setAttribute('aria-label','Branch structure view');
    const options=[[tree,'branches','Branch diagram'],[pedigree,'fathers','Recorded fathers']];
    for (const [panel,key,text] of options) {
      panel.id='line-pane-'+key;
      const button=node('button',text);button.type='button';button.setAttribute('aria-controls',panel.id);
      button.onclick=()=>show(key,true);menu.append(button);
    }
    function show(mode,save) {
      options.forEach(([panel,key],i)=>{
        panel.hidden=mode!==key;
        menu.children[i].setAttribute('aria-pressed',String(mode===key));
      });
      if (save) saveQuery({structure:mode==='fathers'||new URLSearchParams(location.search).has('audit')?mode:''});
    }
    tree.before(menu);
    show(query.get('structure')==='fathers'||(!query.has('structure')&&query.has('audit')&&!query.has('focus'))?'fathers':'branches',false);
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

  // Panels stay separate even when two studies use the same marker count.
  function panelURL(panel,a,b) {
    return 'ydna.html?'+new URLSearchParams({panel:panel.id,left:a,right:b})+'#compare';
  }
  function groupTitle(panel,id) {return panel.byId.get(id).title;}
  function panelSection(key,title,render) {
    if (!measurements.length) return;
    const container=get(key);
    const picker=choose(measurements.map(p=>[p.id,p.study.title+' · '+p.size+' markers']),'panel');
    const area=node('div',null,'line-report'), source=node('p');
    const bar=node('div',null,'reader-filters');
    bar.append(field('Published comparison',picker));
    container.append(node('h3',title),bar,source,area);
    function draw(save) {
      const panel=measurements.find(p=>p.id===picker.value);
      source.replaceChildren(anchor(panel.study.url,panel.study.title),' · '+panel.size+' markers · '+panel.study.status);
      if (panel.study.limitations) source.append(node('span',panel.study.limitations,'line-limit'));
      area.replaceChildren();
      if (save) saveQuery({panel:panel.id,left:'',right:''});
      render(area,panel);
    }
    picker.onchange=()=>draw(true);draw(false);
  }

  function reportedPair(area,panel) {
    const options=panel.groups.map(g=>[g.id,g.title]);
    const a=choose(options,'left',panel.entries[0].from),b=choose(options,'right',panel.entries[0].to);
    const swap=node('button','Swap reported groups'), bar=node('div',null,'reader-filters');
    const content=node('div'), actions=node('div',null,'reader-links');content.setAttribute('aria-live','polite');
    bar.append(field('First reported group',a),swap,field('Second reported group',b));
    area.append(bar,content,actions);
    function compare(save) {
      const record=panel.lookup(a.value,b.value);
      const title=groupTitle(panel,a.value)+' and '+groupTitle(panel,b.value);
      content.replaceChildren(node('h4',title));actions.replaceChildren();
      const summary=a.value===b.value?'Choose two different groups.':!record?'No comparison is published for this pair.':
        record.conflict?'The published distances disagree.':record.distance==null?'The supplied comparison was rejected.':
        'Reported genetic distance · '+record.distance+' across '+panel.size+' markers.';
      content.append(node('p',summary,'distance-summary'));
      if (record) {
        for (const row of record.rows) {
          const facts=node('p',[row.reported_distance,row.status,row.note].filter(v=>v!=null).join(' · '));
          content.append(facts,links(row.evidence));
        }
        copyAction(actions,'Copy reported comparison',()=>[title,summary,panel.study.title,panel.study.limitations,
          new URL(panelURL(panel,a.value,b.value),location.href).href].filter(Boolean).join('\n'));
      }
      if (save) saveQuery({panel:panel.id,left:a.value,right:b.value});
    }
    swap.onclick=()=>{const left=a.value;a.value=b.value;b.value=left;compare(true);};
    a.onchange=b.onchange=()=>compare(true);compare(false);
  }

  function matches(area,panel) {
    const search=node('input');search.type='search';search.value=query.get('matchSearch')||'';
    const statuses=[...new Set(panel.entries.map(e=>e.status))].sort();
    const status=choose([['','All assessments'],...statuses.map(value=>[value,value])],'matchStatus');
    const sort=node('button'), exportRows=node('button','Download matches CSV');
    const count=node('p',null,'reader-count'), results=node('div');count.setAttribute('role','status');
    const bar=node('div',null,'reader-filters');
    bar.append(field('Search reference matches',search),field('Match assessment',status),sort,exportRows);
    let descending=query.get('matchSort')==='high', data=[];
    const label=id=>groupTitle(panel,id);
    const pages=pager('Reference matches',render);
    area.append(bar,count,results,pages.element);
    function render(n) {
      const visible=data.slice(n*25,n*25+25);
      results.replaceChildren(table('Reported comparisons',['First group','Second group','Distance','Assessment','Source','Open'],
        visible.map(r=>[label(r.from),label(r.to),r.reported_distance,r.status,
          r.evidence.length?links(r.evidence):anchor(panel.study.url,panel.study.title),anchor(panelURL(panel,r.from,r.to),'Compare')])));
      pages.update(n,Math.ceil(data.length/25));
    }
    function filter(save) {
      const terms=fold(search.value).trim().split(/\s+/);
      data=panel.entries.filter(r=>(!status.value||status.value===r.status) &&
        terms.every(t=>fold([label(r.from),label(r.to),r.note,r.status,r.reported_distance].join(' ')).includes(t)))
        .sort((a,b)=>(a.reported_distance-b.reported_distance)*(descending?-1:1));
      sort.textContent=descending?'Distance · high to low':'Distance · low to high';
      count.textContent=data.length+' of '+panel.entries.length+' reported comparisons';
      exportRows.disabled=!data.length;render(0);
      if (save) saveQuery({panel:panel.id,matchSearch:search.value,matchStatus:status.value,matchSort:descending?'high':''});
    }
    exportRows.onclick=()=>downloadCSV('reported-matches',[['first','second','distance','markers','status','note','study'],
      ...data.map(r=>[label(r.from),label(r.to),r.reported_distance,panel.size,r.status,r.note,panel.study.url])]);
    search.oninput=status.onchange=()=>filter(true);sort.onclick=()=>{descending=!descending;filter(true);};
    filter(false);
  }

  // Lay out the reported links without implying which group is ancestral.
  function network(panel,graph) {
    const figure=node('figure',null,'line-network');
    const adjacency=new Map(panel.groups.map(g=>[g.id,[]]));
    for (const {a,b,distance} of graph.edges) {
      adjacency.get(a).push([b,distance]);adjacency.get(b).push([a,distance]);
    }
    const byDegree=[...adjacency.keys()].sort((a,b)=>adjacency.get(b).length-adjacency.get(a).length);
    const points=new Map(), segments=[];
    let leaves=0,maxDepth=0;
    // Render a bounded diagram. The table below always lists the complete forest.
    function arrange(id,depth) {
      maxDepth=Math.max(depth,maxDepth);
      const point={id,x:112+depth*224};
      points.set(id,point);
      const children=[];
      for (const [other,distance] of adjacency.get(id)) {
        if (points.size===40 || points.has(other)) continue;
        const child=arrange(other,depth+1);
        children.push(child);segments.push({point,child,distance});
      }
      point.y=children.length ? (children[0].y+children.at(-1).y)/2 : 44+leaves++*86;
      return point;
    }
    for (const id of byDegree) {
      if (points.size===40) break;
      if (!points.has(id)) arrange(id,0);
    }
    const make=(tag,attributes,text)=>{
      const el=document.createElementNS('http://www.w3.org/2000/svg',tag);
      for (const [key,value] of Object.entries(attributes)) el.setAttribute(key,value);
      if (text!=null) el.textContent=text;
      return el;
    };
    const width=224*(maxDepth+1),height=86*leaves;
    const svg=make('svg',{viewBox:`0 0 ${width} ${height}`,width,height,role:'group','aria-label':'Reported distance network'});
    for (const {point:a,child:b,distance} of segments) {
      const x=a.x+112;
      const link=make('a',{href:panelURL(panel,a.id,b.id),
        'aria-label':groupTitle(panel,a.id)+' and '+groupTitle(panel,b.id)+' · distance '+distance});
      link.append(make('path',{d:`M${a.x} ${a.y} C${x-28} ${a.y} ${x-28} ${b.y} ${b.x} ${b.y}`}),
        make('circle',{cx:x+28,cy:b.y,r:15}),make('text',{x:x+28,y:b.y+4},distance));
      svg.append(link);
    }
    for (const p of points.values()) {
      const label=groupTitle(panel,p.id),group=make('g',{transform:`translate(${p.x},${p.y})`});
      group.append(make('title',{},label),make('circle',{r:7}),
        make('text',{y:-15},label.length>25?label.slice(0,24)+'…':label));
      svg.append(group);
    }
    const pane=node('div',null,'line-table');pane.tabIndex=0;pane.setAttribute('role','region');
    pane.setAttribute('aria-label','Graph of reported comparisons');
    pane.append(svg);
    figure.append(pane,node('figcaption',(points.size<panel.groups.length?'First '+points.size+' groups. ':'')+
      'Select a numbered link to inspect its published distance. Spacing is for legibility.'));
    return figure;
  }
  function distances(area,panel) {
    const label=id=>groupTitle(panel,id);
    const cells=node('div'), csv=node('button','Download reported matrix CSV');
    const info=node('p','A dash means no comparison is published. Conflicting or rejected distances are excluded from the network.');
    const graph=forest(panel);
    const navigation=pager('Reported matrix rows',renderRows);
    const column=select(panel.groups.map(g=>[g.id,g.title]));
    const bar=node('div',null,'reader-filters');bar.append(field('First matrix column',column),csv);
    area.append(info,bar,cells,navigation.element);
    let page=0;
    function cell(a,b,raw) {
      const entry=panel.lookup(a.id,b.id);
      if (!entry) return raw?'':'—';
      const text=entry.conflict?'Conflict':entry.distance??'Rejected';
      return raw?text:anchor(panelURL(panel,a.id,b.id),String(text));
    }
    function renderRows(index) {
      page=index;
      const rows=panel.groups.slice(page*20,page*20+20), columns=panel.groups.slice(column.selectedIndex,column.selectedIndex+12);
      cells.replaceChildren(table('Published distances · '+panel.size+' markers',['Group',...columns.map(c=>c.title)],
        rows.map(a=>[a.title,...columns.map(b=>cell(a,b,false))])));
      navigation.update(page,Math.ceil(panel.groups.length/20));
    }
    column.onchange=()=>renderRows(page);
    csv.onclick=()=>{
      const columns=panel.groups.slice(column.selectedIndex,column.selectedIndex+12);
      downloadCSV('reported-distances',[['group',...columns.map(c=>c.title)],
        ...panel.groups.map(a=>[a.title,...columns.map(b=>cell(a,b,true))])]);
    };
    renderRows(0);
    area.append(node('h4','One minimum spanning arrangement'),
      node('p',graph.edges.length+' links · '+graph.components+' connected groups. Equal distances can admit several arrangements. Lines show similarity, without a direction of descent.'));
    if (graph.edges.length) {
      area.append(network(panel,graph));
      const result=node('div');
      const pages=pager('Network links',draw);
      function draw(n) {
        result.replaceChildren(table('Shortest links connecting the reported groups',['First group','Distance','Second group','Source'],
          graph.edges.slice(n*25,n*25+25).map(e=>[label(e.a),e.distance,label(e.b),anchor(panelURL(panel,e.a,e.b),'Check comparison')])));
        pages.update(n,Math.ceil(graph.edges.length/25));
      }
      area.append(result,pages.element);draw(0);
    }
  }

  function matrix() {
    panelSection('distances','Reported STR distances',distances);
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
    const detail=node('div'),scenario=node('section',null,'line-scenario');
    const result=node('p');result.setAttribute('role','status');
    const outcome=choose([['','No reliable report yet'],['both','Both lines share the change'],
      ['neither','Neither line shows the change'],['mixed','Only one line shows the change']],'scenario');
    const left=select([]),right=select([]),pair=node('div',null,'reader-filters');
    pair.append(field('First child line',left),field('Second child line',right));
    scenario.append(node('h3','Explore a possible result'),
      node('p','This exercise leaves the published tree and its evidence unchanged.'),pair,
      field('Hypothetical result for a proposed change',outcome),result);
    box.append(field('Parent of the split',control),detail,scenario);
    function explain(update) {
      const a=branchById.get(left.value),b=branchById.get(right.value);
      const messages={
        '':'The proposed change cannot place the split. Look for comparable reports from both lines.',
        both:'The change could predate the split. Check an earlier branch to narrow down where it arose.',
        neither:'The change does not separate these lines. Check the proposed assignment and the coverage of each report.',
        mixed:'The change could distinguish the two lines. Confirm the direction and seek an independent report from the same side.'
      };
      result.textContent=a.name+' and '+b.name+' · '+messages[outcome.value];
      if (update) saveQuery({split:control.value,sideA:a.id,sideB:b.id,scenario:outcome.value});
    }
    outcome.onchange=()=>explain(true);
    for (const [input,other] of [[left,right],[right,left]]) input.onchange=()=>{
      if (input.value===other.value) other.value=[...other.options].find(o=>o.value!==input.value).value;
      explain(true);
    };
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
      for(const [i,input] of [left,right].entries()){
        input.replaceChildren(...later.map(b=>new Option(b.name,b.id)));
        const saved=!save&&query.get(i?'sideB':'sideA');
        input.value=later.some(b=>b.id===saved)?saved:later[i].id;
      }
      if (right.value===left.value)right.value=later.find(b=>b.id!==left.value).id;
      if (save)outcome.value='';
      explain(save);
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
      if (study.limitations) article.append(node('p',study.limitations,'line-limit'));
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
    const copy=copyAction(get('goals'),'Copy research request',()=>[
      'I am checking the following published paternal-line questions.',
      ...selected.map(([,name,url,question])=>name+' — '+question+' '+new URL(url,location.href).href),
      'Could you share a public citation, the date of the assessment and its limitations? Please omit private details and raw test data.'
    ].join('\n\n'));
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
      copy.disabled=button.disabled=!selected.length;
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
    copyAction(box,'Copy research summary',()=>[
      'Published paternal-line studies',
      ...studies.map(s=>[s.title,s.summary,s.limitations,new URL(s.url,location.href).href].filter(Boolean).join(' · ')),
      'Published branch model · '+new URL('ydna/lines.json',location.href).href,
    ].join('\n\n'));
    if (studies.length) box.append(table('Published interpretations',['Study','Status','Updated','Source material'],
      studies.map(s=>[anchor(s.url,s.title),s.status,s.updated_on||'Undated',links(s.references.map(r=>[r.url,r.label]))])));
    box.append(exportData);
  }

  const init = {'dna-overview':branchEvidence,overview:story, origins, 'mutation-tree':tree, 'str-network':matrix,
    roots:()=>panelSection('matches','Reference matches',matches),
    compare:()=>panelSection('reported','Reported comparison',reportedPair),
    'snp-splits':forks, 'sapp-model':models, 'next-steps':goals, sources};
  const visited = new Set();
  const chapters = [...root.querySelectorAll('.line-chapter')];
  const nav = [...root.querySelectorAll('.line-nav a')];
  if (!continuous) nav.push(...document.querySelectorAll('#nav-dna [data-line-chapter]'));
  // Keep every chapter addressable in the long edition. One set of controls
  // opens all evidence or restores the shorter reading route.
  const disclosures=new Map();
  function evidenceFolds(active) {
    if (!continuous) return;
    if (disclosures.size) {
      const fold=disclosures.get(active);
      if (fold) fold.open=true;
      return;
    }
    const overview=new Set(['overview','mutation-tree','roots','str-network']);
    const bar=node('div',null,'line-folds');
    bar.setAttribute('role','group');bar.setAttribute('aria-label','Evidence detail');
    const brief=node('button','Overview'),all=node('button','Full evidence');
    brief.type=all.type='button';
    bar.append(brief,all);
    const mast=root.querySelector('.line-mast'), index=root.querySelector('.line-nav');
    mast.after(bar);
    // Keep the same chapter links and reading position as the header changes size.
    const narrow=matchMedia('(max-width:760px)'), wide=matchMedia('(min-width:1100px)');
    function arrange() {
      const parent=wide.matches?toggle.parentElement:root;
      const next=wide.matches?toggle:narrow.matches?bar:mast;
      if (index.parentElement===parent && index.nextSibling===next) return;
      // A single resize can cross both breakpoints. Move only once and
      // preserve keyboard focus and the strip's horizontal scroll position.
      if (parent.moveBefore) parent.moveBefore(index,next);
      else {
        const focused=index.contains(document.activeElement) && document.activeElement;
        const offset=index.scrollLeft;
        parent.insertBefore(index,next);
        index.scrollLeft=offset;
        if (focused) focused.focus({preventScroll:true});
      }
    }
    arrange();
    narrow.addEventListener('change',arrange);
    wide.addEventListener('change',arrange);
    function update() {
      const entries=[...disclosures];
      all.setAttribute('aria-pressed',String(entries.every(([,d])=>d.open)));
      brief.setAttribute('aria-pressed',String(entries.every(([c,d])=>d.open===overview.has(c.id))));
    }
    for (const chapter of chapters) {
      const title=chapter.querySelector(':scope > h2');
      if (!title) continue;
      const block=node('details',null,'line-disclosure'),summary=node('summary');
      summary.append(title);
      block.append(summary,...chapter.childNodes);
      chapter.append(block);
      disclosures.set(chapter,block);
      block.open=query.get('detail')==='full'||overview.has(chapter.id)||chapter===active;
      block.addEventListener('toggle',update);
    }
    function chooseDepth(full) {
      for (const [chapter,block] of disclosures) block.open=full||overview.has(chapter.id);
      const selected=index.querySelector('[aria-current]');
      const clear=!full&&selected&&![...overview,'dna-overview'].includes(selected.hash.slice(1));
      saveQuery({detail:full?'full':''},clear);
      update();
      if (clear) show(false);
    }
    brief.onclick=()=>chooseDepth(false);
    all.onclick=()=>chooseDepth(true);
    index.addEventListener('click',event=>{
      const link=event.target.closest('a');
      if (link?.hash&&link.hash===location.hash) follow(true);
    });
    let closed=[];
    window.addEventListener('beforeprint',()=>{
      closed=[...disclosures.values()].filter(d=>!d.open);
      for(const d of closed)d.open=true;
    });
    window.addEventListener('afterprint',()=>{for(const d of closed)d.open=false;closed=[];});
    update();
  }
  function show(move) {
    const linked = !location.hash && ['person','familyGroup','placeGroup','studyGroup'].some(k=>query.has(k));
    const aliases=new Map([['story-reading','overview'],['pedigree-subtree','mutation-tree'],
      ['story-arrival','overview'],['story-north','overview'],['story-surname','overview'],
      ['story-ulster','overview'],['story-family','overview'],['story-next','next-steps'],
      ['origin-dates','origins'],['basal-pool','roots'],['marker-placement','roots'],['match-neighbourhood','roots'],
      ['str-evidence','str-network'],['yfull-check','origins'],['method','sources']]);
    const hash=location.hash.slice(1);
    const active=chapters.find(c=>c.id===(linked?'roots':aliases.get(hash)||hash))||chapters[0];
    for (const chapter of chapters) {
      chapter.hidden=!continuous && chapter!==active;
      if (chapter.hidden || visited.has(chapter.id)) continue;
      init[chapter.id]?.();
      if (chapter.id!=='dna-overview') readings(chapter.id);
      visited.add(chapter.id);
    }
    evidenceFolds(active);
    preserve();
    const diagram=active.querySelector('.line-chart-scroll');
    if (diagram) diagram.scrollLeft=Math.max(0,diagram.querySelector('[aria-current]').offsetLeft-12);
    for (const a of nav) {
      if (a.hash==='#'+active.id) {
        a.setAttribute('aria-current','location');
        if (continuous) {
          const strip=a.parentElement;
          if (a.offsetLeft<strip.scrollLeft||a.offsetLeft+a.offsetWidth>strip.scrollLeft+strip.clientWidth)
            strip.scrollLeft=a.offsetLeft-(strip.clientWidth-a.offsetWidth)/2;
        }
      }
      else a.removeAttribute('aria-current');
    }
    const mast=root.querySelector('.line-mast');
    if (!continuous && active!==mast) {
      const title=active.querySelector(':scope > h2');
      title.setAttribute('role','heading');title.setAttribute('aria-level','1');
    }
    if (move) {
      active.tabIndex=-1;
      active.focus({preventScroll:true});
      (continuous?active:root.querySelector('.line-nav')).scrollIntoView({block:'start'});
    } else if (continuous && (linked || hash) && active!==mast) {
      active.scrollIntoView({block:'start'});
    }
  }
  function follow(move){
    show(move);
    if(['#story-reading','#story-surname'].includes(location.hash)){
      const guide=document.getElementById(location.hash.slice(1));
      if(guide){
        guide.open=true;
        guide.scrollIntoView({block:'start'});
      }
    }
    if(['#branch-evidence','#v3-dna-board','#dna-branch-pages'].includes(location.hash)) {
      get('clades')?.scrollIntoView({block:'start'});
    }
  }
  follow(false);
  window.addEventListener('hashchange',()=>follow(true));
})();

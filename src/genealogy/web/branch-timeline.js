/* Follow one published line. No branch date or ancestor location is inferred here. */
(() => {
  'use strict';
  const box = document.querySelector('[data-branch-history]');
  const branches = window.GENEALOGY_BRANCHES || [];
  if (!box || !branches.length) return;
  const {node, anchor, field, select, saveQuery, download, fold} = window.GenealogyReader;
  const byId = new Map(branches.map(r => [r.id,r]));
  const slug = r => r.url.split('/').pop().replace(/\.html$/, '');
  const children = new Map(), readings = new Map();
  for (const r of branches) {
    if (!children.has(r.parent)) children.set(r.parent, []);
    children.get(r.parent).push(r);
  }
  for (const study of window.GENEALOGY_PATERNAL?.studies || []) {
    for (const ref of study.references || []) {
      if (!readings.has(ref.url)) readings.set(ref.url,new Set());
      readings.get(ref.url).add(study);
    }
  }
  // Intervals are navigation labels only. Keep the original text, including
  // uncertain or undated stages, and the published parent order throughout.
  function period(date) {
    const match = String(date || '').match(/^(?:c\.?|ca\.?|about|circa|~)?\s*([\d,]+)\s*(BCE?|CE|AD)?$/i);
    if (!match || !Number(match[1].replaceAll(',',''))) return 'Other dates';
    const year = Number(match[1].replaceAll(',',''));
    if (/^BC/i.test(match[2])) return year > 3000 ? 'Deep ancestry' : 'Early history';
    if (year < 1000) return 'Early history';
    if (year < 1500) return 'Medieval';
    if (year < 1800) return 'Early modern';
    return 'Recent centuries';
  }
  const trace = id => {
    const rows = [], seen = new Set();
    while (byId.has(id) && !seen.has(id)) {
      const row = byId.get(id);
      rows.push(row); seen.add(id); id = row.parent;
    }
    return rows.reverse();
  };
  function bookmarked() {
    let token;
    try {token = decodeURIComponent(location.hash.slice(1));} catch (_) {return;}
    if (!token) return;
    return byId.get(token) || branches.find(r => 'stage-' + slug(r) === token ||
      slug(r) === token.toLowerCase() || fold(r.name) === fold(token));
  }
  const presentation=!!box.closest('.lineage-presentation');
  const route=presentation?'paternal-lineage.html':'paternal-timeline.html';
  const alternate=document.querySelector('[data-lineage-switch]');
  function preserveView(){
    if(!alternate)return;
    const path=presentation?'paternal-timeline.html':'paternal-lineage.html';
    const fragment=location.hash==='#lineage-trace'?'':location.hash;
    alternate.href=path+location.search+fragment;
  }
  const params = new URLSearchParams(location.search);
  const branch = select(branches.map(r=>[r.id,r.name]));
  const deepest = branches.reduce((best,r) => r.depth > best.depth ||
    (r.depth === best.depth && r.anchors?.length > best.anchors?.length) ? r : best);
  const selected = params.get('branch') || params.get('stage');
  branch.value = (byId.get(selected) || branches.find(r=>r.name===selected) || deepest).id;
  let full = params.get('ancestry') === 'all', cards = [], active = -1;
  const filters = node('div', null, 'reader-filters');
  const deep = node('button'), data = node('button', 'Download this line');
  deep.type = data.type = 'button'; deep.setAttribute('aria-controls','line-stages');
  const list=presentation?'paternal-timeline.html#all-branches':'#all-branches';
  filters.append(field('Trace one branch',branch),deep,data,anchor(list,'Browse all branches'));
  const intro = node('p', 'The dates belong to the reported branch model. Read each placement alongside the historical evidence. Geographic anchors are interpretations supplied by the study author.', 'line-caution');
  const jumps = node('nav', null, 'stage-jumps'); jumps.setAttribute('aria-label','Timeline progress');
  const progress = node('div',null,'line-progress'); progress.setAttribute('aria-hidden','true');
  const label = node('p'), now = node('strong');
  label.append('Now viewing ',now);
  const links = node('div',null,'stage-links'), references = node('div',null,'stage-references');
  references.setAttribute('aria-live','polite');
  jumps.append(progress,label,links,references);
  const stages = node('ol',null,'line-stages');stages.id='line-stages';
  box.append(intro,filters,jumps,stages);

  const timelineMenu = !presentation && document.querySelector('#nav-dna [data-view="paternal-timeline"]');
  const periodLinks = new Map();
  function show(index) {
    if (!cards[index] || index === active) return;
    cards[active]?.link.removeAttribute('aria-current');
    active=index;
    const {link,row,studies} = cards[index];
    link.setAttribute('aria-current','step');
    for (const [era, item] of periodLinks) {
      if (era===period(row.date)) item.setAttribute('aria-current','step');
      else item.removeAttribute('aria-current');
    }
    now.textContent=period(row.date)+' · '+row.name+' · '+(row.date||'Date unknown');
    const title = studies.length ? 'Sources and context' : 'History and placements';
    references.replaceChildren(anchor('#history-'+slug(row),title),anchor(row.url,row.name));
    for (const study of studies.slice(0,2)) references.append(anchor(study.url,study.title));
    progress.style.width=((index+1)*100/cards.length)+'%';
    // Scroll the horizontal strip only. Never steal focus from the article.
    const a = links.getBoundingClientRect(), b = link.getBoundingClientRect();
    if (b.left < a.left || b.right > a.right) links.scrollLeft += b.left-a.left-12;
  }

  function branchList(row,related,siblings) {
    const group=node('details',null,'timeline-branches'),list=node('ul');
    group.id=(siblings?'siblings-':'branches-')+slug(row);
    const label=siblings?'Sister branches of ':'Younger branches from ';
    group.append(node('summary',label+row.name+' · '+related.length.toLocaleString()),list);
    for (const other of related) {
      const li=node('li'),links=node('p',null,'reader-links');
      const params=new URLSearchParams({branch:other.id});
      if (full) params.set('ancestry','all');
      const compare=new URLSearchParams({a:row.id,b:other.id});
      const name=anchor(route+'?'+params+'#stage-'+slug(other),other.name);
      const count=other.people.length;
      li.append(name,' · '+(other.date||'Date unknown'),
        node('p',count.toLocaleString()+' documentary placement'+(count===1?'':'s'),'meta'));
      links.append(anchor(other.url,'Branch evidence'),anchor('branch-comparison.html?'+compare,'Compare with '+row.name));
      li.append(links);list.append(li);
    }
    return group;
  }

  function stage(row) {
    const studies = [...(readings.get(row.url)||[])];
    const id=slug(row), item=node('li'), era=period(row.date);
    item.id='stage-'+id; item.tabIndex=-1;
    item.dataset.period=era;
    const heading=node('h2',null,'stage-name'); heading.append(node('span',row.date||'Date unknown'),row.name);
    const pair=node('div',null,'stage-pair');
    const evidence=node('section',null,'stage-card'), history=node('section',null,'stage-card');
    evidence.id='evidence-'+id; history.id='history-'+id;
    evidence.tabIndex=history.tabIndex=-1;
    evidence.append(node('h3','Branch evidence'),anchor(row.url,row.name,'stage-branch'));
    const facts = node('dl');
    const fact=(term,value)=>{const dd=node('dd');dd.append(value);facts.append(node('dt',term),dd);};
    fact('Reported date',row.date||'No date supplied');
    const parent=byId.get(row.parent);
    fact('Parent branch',parent?anchor('#stage-'+slug(parent),parent.name):'Root of this model');
    fact('Placements',String(row.people.length));
    evidence.append(facts);
    if (row.note) evidence.append(node('p',row.note));
    for (const point of row.anchors||[]) {
      const place=node('p','Mapped context · ');
      place.append(anchor(point.url,point.place));
      if (Number.isFinite(point.latitude) && Number.isFinite(point.longitude))
        place.append(' · ',anchor('advanced-map.html?timeline=1','Show on map'));
      evidence.append(place);
    }
    const cross=node('p',null,'reader-links');
    cross.append(anchor('branch-comparison.html?a='+encodeURIComponent(row.id),'Compare this branch'),
      anchor('dna.html?branch='+encodeURIComponent(row.id)+'#dna-lines','Documentary lines'));
    evidence.append(cross);
    if (parent) {
      const siblings=children.get(parent.id).filter(r=>r!==row);
      if(siblings.length)evidence.append(branchList(row,siblings,true));
    }
    history.append(node('h3','History and sources'));
    for (const study of studies) {
      const name=node('h4'); name.append(anchor(study.url,study.title));
      history.append(name,node('p',study.status+(study.updated_on?' · '+study.updated_on:''),'meta'));
      if (study.summary || study.conclusion) history.append(node('p',study.summary||study.conclusion));
      const citations=study.references.filter(ref=>ref.url!==row.url);
      if (citations.length) {
        const refs=node('details'),list=node('ul');
        refs.append(node('summary','Related sources and records · '+citations.length),list);
        for (const ref of citations) {const li=node('li');li.append(anchor(ref.url,ref.label));list.append(li);}
        history.append(refs);
      }
    }
    if (row.people.length) {
      const list=node('ul');
      for (const [,name,url,note] of row.people) {
        const li=node('li');li.append(anchor(url,name));if(note)li.append(' · '+note);list.append(li);
      }
      history.append(node('h4','Documentary placements'),list);
    }
    if (!studies.length&&!row.people.length) history.append(node('p','No historical account or documentary placement is published for this stage.'));
    const next=children.get(row.id)||[];
    if (next.length>1) history.append(branchList(row,next,false));
    else if (next.length) {
      const onward=node('p',null,'reader-links');
      for (const r of next) onward.append(anchor(route+'?branch='+encodeURIComponent(r.id)+
        (full?'&ancestry=all':'')+'#stage-'+slug(r),r.name));
      history.append(node('h4','Follow a younger branch'),onward);
    }
    const toggle=node('div',null,'stage-toggle');
    toggle.setAttribute('role','group');toggle.setAttribute('aria-label',row.name);
    function switchTo(side) {
      pair.dataset.side=side;
      for (const b of toggle.children) b.setAttribute('aria-pressed',String(b.dataset.side===side));
    }
    for (const [side,text] of [['evidence','Evidence'],['history','History']]) {
      const button=node('button',text); button.type='button';button.dataset.side=side;
      button.setAttribute('aria-controls',side+'-'+id);button.onclick=()=>switchTo(side);toggle.append(button);
    }
    switchTo('evidence');
    pair.append(evidence,history);
    item.append(heading,toggle,pair);
    const link=anchor('#'+item.id,row.name);
    link.title=era+' · '+(row.date||'Date unknown');
    return {item,link,row,studies,switchTo};
  }

  function build(save) {
    const path=trace(branch.value);
    const recent=path.filter(r=>period(r.date)!=='Deep ancestry');
    if (!recent.length) full=true;
    deep.hidden=recent.length===path.length || !recent.length;
    deep.textContent=full?'Hide deep ancestry':'Show deep ancestry';
    deep.setAttribute('aria-expanded',String(full));
    const visible=full?path:recent;
    cards=visible.map(stage);
    stages.replaceChildren(...cards.map(c=>c.item));
    const groups=new Map();
    for (const card of cards) {
      const era=period(card.row.date);
      if (!groups.has(era)) {
        const group=node('div', null, 'stage-period');
        group.append(anchor(card.link.getAttribute('href'),era));groups.set(era,group);
      }
      groups.get(era).append(card.link);
    }
    links.replaceChildren(...groups.values());
    if (timelineMenu) {
      for (const item of periodLinks.values()) item.parentElement.remove();
      periodLinks.clear();
      const items = document.createDocumentFragment();
      for (const [era, group] of groups) {
        const item = node('li',null,'nav-period');
        const jump = anchor(group.firstElementChild.getAttribute('href'),era);
        periodLinks.set(era,jump);
        item.append(jump); items.append(item);
      }
      timelineMenu.parentElement.after(items);
    }
    data.onclick=()=>download('paternal-line.json',JSON.stringify(visible,null,2)+'\n');
    active=-1; show(0);
    if (save) {
      try {window.history.replaceState(window.history.state,'',location.pathname+location.search);} catch (_) {}
      saveQuery({branch:branch.value,stage:'',ancestry:full?'all':''});
      preserveView();
    }
  }
  function follow(start=false) {
    preserveView();
    const detail=location.hash.match(/^#(history|evidence|branches|siblings)-(.+)$/);
    const history=detail&&['history','branches'].includes(detail[1]);
    const row=detail ? branches.find(r=>slug(r)===detail[2]) : bookmarked();
    let index=cards.findIndex(c=>c.row===row);
    if (start || (row && index<0)) {
      if (row && !trace(branch.value).includes(row)) branch.value=row.id;
      if (row && period(row.date)==='Deep ancestry') full=true;
      build(false);
      index=cards.findIndex(c=>c.row===row);
    }
    if (row && index>=0) {
      if (detail) cards[index].switchTo(history?'history':'evidence');
      show(index);
      let target=(detail&&document.getElementById(location.hash.slice(1)))||cards[index].item;
      if (target.matches('details')) {
        target.open=true;
        target=target.querySelector('summary');
      }
      target.focus({preventScroll:true});target.scrollIntoView({block:'start'});
    }
  }
  let pending=false;
  function track() {
    if (pending) return;
    pending=true;
    requestAnimationFrame(()=>{
      pending=false;
      const edge=Math.max(jumps.getBoundingClientRect().bottom+55,innerHeight*.33);
      let low=0, high=cards.length;
      while (low+1<high) {
        const mid=Math.floor((low+high)/2);
        if (cards[mid].item.getBoundingClientRect().top<=edge) low=mid;
        else high=mid;
      }
      show(low);
    });
  }
  deep.onclick=()=>{full=!full;build(true);};
  branch.onchange=()=>build(true);
  references.addEventListener('click',event=>{
    const link=event.target.closest('a');
    if (link?.hash && link.hash===location.hash) follow();
  });
  window.addEventListener('hashchange',()=>follow());
  window.addEventListener('scroll',track,{passive:true});
  window.addEventListener('resize',track);
  follow(true);
})();

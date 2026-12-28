/* Local quick views. The full profile, citation and assertion remain the canonical readings. */
(() => {
  'use strict';
  const {anchor, node, peek, loadScript, familyIndex, eventDate, root} = window.GenealogyReader;
  const dialog = node('dialog',null,'research-preview');
  const head = node('div',null,'preview-head');
  const back = node('button','← Back'), close = node('button','Close');
  const kindLabel = node('span',null,'eyebrow'), content = node('div',null,'preview-body');
  head.append(back,kindLabel,close);
  close.setAttribute('aria-label','Close preview');
  back.type=close.type='button';
  dialog.setAttribute('aria-labelledby','preview-title');
  content.setAttribute('aria-live','polite');
  dialog.append(head,content);
  document.body.append(dialog);
  const stack=[];
  let opener, version=0, family, records;
  const url = (path,label,cls) => anchor(root+path,label,cls);
  const join = (...text) => text.filter(Boolean).join(' · ');
  const title = label => {
    const h=node('h2',label);
    h.id='preview-title';
    return h;
  };
  close.onclick=()=>dialog.close();
  dialog.onclick=e=>{
    if (e.target!==dialog) return;
    const rect=dialog.getBoundingClientRect();
    if (e.clientX<rect.left||e.clientX>rect.right||e.clientY<rect.top||e.clientY>rect.bottom) dialog.close();
  };
  dialog.onclose=()=>{
    if (dialog.open) return;
    version++;
    stack.length=0;
    content.replaceChildren();
    family=records=null;
    opener?.focus({preventScroll:true});
    opener=null;
  };
  back.onclick=()=>{
    stack.pop();
    display();
  };
  function open(kind,value,button) {
    if (!dialog.open) {
      opener=button;
      stack.length=0;
    }
    if (stack.length) stack.at(-1).scroll=dialog.scrollTop;
    stack.push({kind,value});
    display();
  }
  async function display() {
    const step=++version, {kind,value}=stack.at(-1);
    kindLabel.textContent={person:'Person / quick view',record:'Source / record association',evidence:'Evidence / source assessment'}[kind];
    back.hidden=stack.length===1;
    content.replaceChildren(title('Loading…'));
    content.setAttribute('aria-busy','true');
    if (!dialog.open) dialog.showModal();
    close.focus({preventScroll:true});
    dialog.scrollTop=0;
    const panel=node('div');
    try {
      if (kind==='person') await biography(panel,value);
      else if (kind==='record') await record(panel,value);
      else await assertion(panel,value);
    } catch {
      panel.replaceChildren(title('This preview is unavailable'),node('p','Close this panel to follow the full link in the results.'));
    }
    if (step!==version || !dialog.open) return;
    content.replaceChildren(...panel.childNodes);
    content.removeAttribute('aria-busy');
    dialog.scrollTop=stack.at(-1)?.scroll||0;
  }

  async function familyData() {
    if (family) return family;
    const data=await loadScript('data/site-data','GENEALOGY_SITE_DATA',d=>Array.isArray(d?.people));
    const byID=new Map(data.people.map(p=>[p.id,p])), urls=data.site.people_urls;
    const byPath=new Map(Object.entries(urls).map(([id,path])=>[path,id]));
    const byPlace=new Map(data.places.map(p=>[p.id,p.name]));
    const level=r=>data.site.grade_confidence?.[r.grade]||r.confidence;
    const index=familyIndex(byID,data.relationships,level);
    family={data,byID,byPath,urls,byPlace,index};
    return family;
  }
  async function recordData() {
    if (records) return records;
    const index=await loadScript('data/records-index','GENEALOGY_RECORDS_INDEX',d=>Array.isArray(d?.rows));
    const facets=await loadScript('data/record-facets','GENEALOGY_RECORD_FACETS',d=>d&&typeof d==='object');
    records=new Map();
    for (const row of index.rows) {
      const f=facets[row.u];
      if (f?.[4]) records.set(f[4],{row,f,kind:index.types[row.k]||row.k});
    }
    return records;
  }
  const name=p=>p.display_name||p.names?.[0]?.value||p.id;
  function peopleList(box,heading,ids,lookup,status) {
    const unique=[...new Set(ids)].filter(id=>lookup.byID.has(id)&&lookup.urls[id]);
    if (!unique.length) return;
    const list=node('ul');
    box.append(node('h3',heading),list);
    for (const id of unique.slice(0,8)) {
      const li=node('li'), person=lookup.byID.get(id);
      li.append(url(lookup.urls[id],name(person)),peek('person',id,name(person)));
      const detail=join(person.external_id,status?.get(id));
      if (detail) li.append(node('small',detail));
      list.append(li);
    }
    if (unique.length>8) box.append(node('p','Showing 8 of '+unique.length+'. Follow the full link for the rest.','meta'));
  }
  async function biography(box,key) {
    const lookup=await familyData();
    const {data,byID,byPath,index,urls,byPlace}=lookup;
    const id=byPath.get(key)||key, person=byID.get(id);
    if (!person) throw Error('No public profile');
    box.append(title(name(person)),node('p',person.external_id||id,'meta'));
    const owned=new Set(person.event_ids||[]);
    const events=data.events.filter(e=>owned.has(e.id)||e.participant_ids?.includes(id))
      .map(e=>window.GenealogyReader.personalEvent(e,id));
    const vitals=events.filter(e=>['birth','baptism','death','burial'].includes(e.kind));
    for (const e of (vitals.length?vitals:events).slice(0,4)) {
      box.append(node('p',join(e.kind.replaceAll('_',' '),eventDate(e),byPlace.get(e.place_id)||e.place_wording),'preview-fact'));
    }
    if (person.notes) box.append(node('p',person.notes.length>650?person.notes.slice(0,650)+'…':person.notes));
    box.append(url(urls[id],'Read full dossier →','button'));
    const relatives=index.relatives(id), status=new Map();
    for (const r of data.relationships) {
      if (r.subject_id!==id && r.object_id!==id) continue;
      const level=data.site.grade_confidence?.[r.grade]||r.confidence;
      if (level==='disproved') continue;
      const label=data.site.grades?.[r.grade]||level||'unassessed';
      const assessment=label+(Number.isInteger(r.estimate)?' ('+r.estimate+'%)':'');
      const relative=r.subject_id===id?r.object_id:r.subject_id;
      status.set(relative,join(status.get(relative),assessment));
    }
    for (const pid of relatives.sibling) if (!status.has(pid)) status.set(pid,'Shared parent in the catalogue');
    const parents=(index.parentsOf.get(id)||[]).map(r=>r.object_id);
    for (const [role,ids] of [['Parents',parents],['Spouses and partners',relatives.spouse],
         ['Children',relatives.child],['Siblings',relatives.sibling]]) peopleList(box,role,ids,lookup,status);
    const groups=await loadScript('data/map-families','GENEALOGY_MAP_FAMILIES').catch(()=>[]);
    for (const [key,label,members] of groups) if (members.includes(id)) {
      box.append(node('h3','Connected family'),url('branches/g-'+key+'.html',label));
    }
  }

  async function record(box,path) {
    const {row,f,kind}=(await recordData()).get(path);
    const meta=f[8]||{};
    box.append(node('p',join(meta.date||row.y||'Undated',kind),'eyebrow'),title(row.title||row.s),
      node('p',join(meta.quality||f[1],f[2]),'preview-fact'));
    if (row.title) box.append(node('h3',row.s));
    if (row.c || meta.repository) box.append(node('p',join(row.c,meta.repository)));
    if (meta.place) box.append(node('p',meta.place));
    if (row.a) box.append(node('p',row.a));
    const links=node('div',null,'reader-links');
    links.append(url(path,'Read record →','button'),url(row.u,'Citation in context'));
    if (meta.url) {
      const source=anchor(meta.url,'Open original source ↗');
      source.target='_blank';source.rel='noopener noreferrer';
      links.append(source);
    }
    box.append(links);
    if (!meta.date && row.y) box.append(node('p','The year comes from linked research. No date is given for the record itself.','meta'));
    if (meta.assessed) {
      box.append(node('h3','Evidence assessments'));
      for (const reading of meta.readings) {
        const article=node('section',null,'preview-reading');
        article.append(node('strong',(reading.supports?'Supports · ':'Challenges · ')+reading.claim));
        if (reading.assessment) article.append(node('p',reading.assessment));
        if (reading.limitation) article.append(node('p','Limitation · '+reading.limitation,'meta'));
        box.append(article);
      }
      if (meta.assessed>meta.readings.length) box.append(url(path,'Read all '+meta.assessed+' assessments'));
    }
    if (f[3]?.length) peopleList(box,'People linked to this record',f[3],await familyData());
  }
  async function assertion(box,row) {
    box.append(node('p',join(row.year,row.tags.mode,row.tags.type),'eyebrow'),title(row.title));
    if (row.detail) box.append(node('p',row.detail));
    box.append(url(row.url,'Read in context →','button'));
    if (row.evidence_urls?.length) {
      box.append(node('h3','Cited sources'));
      const list=node('ul'), refs=await recordData();
      for (const path of row.evidence_urls) {
        const li=node('li'), source=refs.get(path)?.row;
        const label=source?.title||join(source?.s,source?.c)||'Read record';
        li.append(url(path,label),peek('record',path,label));
        list.append(li);
      }
      box.append(list);
    } else box.append(node('p','No direct citation is linked to this entry.','meta'));
    if (row.ids?.length) peopleList(box,'People',row.ids,await familyData());
  }
  window.GenealogyPreview=open;
})();

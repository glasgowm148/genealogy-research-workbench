/* The whole-tree atlas for tree.html: every public person on one radial canvas. Time (or generation) runs
   outward from the centre, each connected group of relatives is a sector around the rim, and lines join
   parents and children (solid) and partners (dashed). site.js offers it as the first tree view and passes
   its helpers in; the layout comes from the build (site.py's atlas_forest), so the drawing and the page's
   readable family list agree. Record values enter the DOM as text only. No network. */
(() => {
'use strict';
const R0=74,R1=520,RIM=18,TAU=Math.PI*2;
// Categories past the eighth share "Other"; the hues stay apart on the paper background.
const PALETTE=['#3f6ea8','#b5762a','#2f7d62','#8a4f9e','#c0504d','#3c97ad','#8c7d22','#c4688f'],OTHER='#a3a89b';
// The badge families of site.css, as dots: documented green, probable gold, possible orange, unassessed grey.
const EVIDENCE=[['documented','Documented','#2e7d4f'],['probable','Probable','#b38a1c'],['possible','Possible','#c8662a'],['unassessed','Unassessed tree link','#8f998a'],['none','No recorded parent','#c9cdbf']];
const MODES={colour:[['country','Country'],['family','Family'],['evidence','Evidence']],arrange:[['year','Year'],['generation','Generation']],show:[['all','Everyone'],['grandparents','Grandparents only']]};
// Kept between redraws of the view (a choice in the person box rebuilds it), and in the address.
let savedState=null;

// ---- The person profile: who, when and where, links out, then Overview, Family and Research tabs. The atlas
// shows it beside its drawing; the tree page's other views show it in their drawer (site.js), through
// window.GenealogyPersonPanel. o: uid, tab() and setTab(key), select(id), selectLabel(name), close(), explore(id).
const kinCache=new WeakMap;
function household(h,id,{parents,partners,children},personLink){
 const {el,personBy,name}=h,box=el('div');
 for(const [label,links] of [['Parents',parents],['Spouses and partners',partners],['Children',children]]){
  const section=el('div',undefined,'atlas-relatives'),list=el('ul');
  section.append(el('h4',label));
  for(const {id:rid,r} of links.get(id)||[]){
   const p=personBy.get(rid);if(!p)continue;
   const li=el('li'),life=h.lifespan(p);
   li.append(personLink(rid,name(p)));
   if(life)li.append(el('span',' '+life,'meta'));
   if(r){
    const badges=el('span',undefined,'atlas-badges');
    badges.append(' ',...h.relBadges(r));li.append(badges);
   }
   list.append(li);
  }
  section.append(list.childElementCount?list:el('p','None recorded.','meta'));
  box.append(section);
 }
 return box;
}

function personPanel(panel,id,h,o){
 const {el,personBy,name}=h,A=h.data.site?.atlas||{},p=personBy.get(id);if(!p)return;
 if(!kinCache.has(h))kinCache.set(h,h.kin());const uidp=o.uid;
 const button=(text,cls)=>{const b=el('button',text,cls);b.type='button';return b;};
 const linkTo=(href,text,cls)=>{const a=el('a',text,cls);a.href=href;return a;};
 panel.hidden=false;panel.replaceChildren();
 const head=el('div',undefined,'atlas-panel-head'),close=button('×','atlas-close');close.setAttribute('aria-label','Close the person profile');close.addEventListener('click',()=>o.close());head.append(el('p','Person profile','eyebrow'),close);
 const title=el('h3',name(p));title.id=uidp;title.tabIndex=-1;
 const [born,died]=h.shownDates(p);
 const life=born==='Unknown'&&died==='Unknown'?'Dates not recorded':
   born==='Unknown'?'Birth unknown · Died '+died:died==='Unknown'?'Born '+born+' · Death unknown':born+' – '+died;
 panel.append(head,el('p',p.external_id||id,'record-id'),title,el('p',life,'lifespan'));
 const actions=el('p',undefined,'atlas-actions'),profile=A.profiles?.[id];
 if(profile){const a=linkTo(profile[1],`${profile[0]} ↗`,'button');a.target='_blank';a.rel='noopener noreferrer';actions.append(a,' ');}
 if(!h.portable)actions.append(linkTo(`${h.prefix}catalogue.html?q=${encodeURIComponent(p.external_id||id)}`,'Catalogue','button button-quiet'));panel.append(actions);
 if(window.GenealogyReader?.savePerson&&h.links[id])actions.append(window.GenealogyReader.savePerson(id));
 const branch=window.GENEALOGY_BRANCHES?.find(b=>b.people.some(([pid])=>pid===id));
 if(branch)panel.append(linkTo(h.prefix+branch.url,'◆ '+branch.name+' · branch placement','person-branch'));
 const reads=el('ul',undefined,'atlas-reads');if(!h.portable&&h.links[id]){const li=el('li');li.append(linkTo(h.links[id],'Read current assessment & sources →'));reads.append(li);const ev=el('li');ev.append(linkTo(`${h.links[id]}#events`,'Open this person’s events and places'));reads.append(ev);}if(reads.childElementCount)panel.append(reads);
 const ev=h.pe(p).sort(h.byDate),regions=[];for(const e of ev){if(e.non_principal_ids?.includes(id))continue;const pl=h.placeBy.get(e.place_id);const r=pl&&h.regionOfPlace(pl);if(r&&regions[regions.length-1]!==r)regions.push(r);}
 if(regions.length)panel.append(el('p',regions.join(' → '),'atlas-route'));
 const tabs=el('div',undefined,'atlas-tabs');tabs.setAttribute('role','tablist');tabs.setAttribute('aria-label',`About ${name(p)}`);const bodies=[];
 const overview=el('dl',undefined,'atlas-facts');for(const e of h.portable?ev:ev.slice(0,8)){const pl=h.eventPlace(e),row=el('div');row.append(el('dt',e.kind.replace(/_/g,' ').replace(/^./,c=>c.toUpperCase())));const dd=el('dd',h.eventDate(e));if(pl)dd.append(el('span',pl,'meta'));row.append(dd);overview.append(row);}
 if(!ev.length)overview.append(el('p','No public events recorded.','meta'));if(!h.portable&&ev.length>8)overview.append(el('p',`${ev.length-8} more events on the person’s page.`,'meta'));
 const fam=household(h,id,kinCache.get(h),(rid,label)=>{
  const b=button(label,'atlas-relative');
  b.setAttribute('aria-label',o.selectLabel(label));b.addEventListener('click',()=>o.select(rid));return b;
 });
 const research=el('div'),claims=(h.claimsOf(id)||[]),studies=h.studies.filter(s=>(s.related_ids||[]).includes(id)),changes=p.changes||[];
 research.append(el('p',claims.length?`${h.plural(claims.length,'claim')} recorded, ${claims.filter(c=>c.status==='supported').length} supported by evidence.`:'No claims recorded yet.'));
 if(studies.length){research.append(el('h4','Studies'));const ul=el('ul');for(const s of studies){const li=el('li');li.append(linkTo(h.studyUrl(s.id),s.title||s.id));ul.append(li);}research.append(ul);}
 if(changes.length)research.append(el('p',`${h.plural(changes.length,'relationship change')} waiting to be made on ${A.tree_name||'the tree'}.`,'meta'));
 if(!h.portable&&h.links[id]){const more=el('p');more.append(linkTo(`${h.links[id]}#research`,'Research notes on the person’s page →'));research.append(more);}
 for(const [key,words,body] of [['overview','Overview',overview],['family','Family',fam],['research','Research',research]]){const tab=button(words),pane=el('div',undefined,'atlas-pane');tab.id=`${uidp}-tab-${key}`;pane.id=`${uidp}-pane-${key}`;tab.setAttribute('role','tab');tab.setAttribute('aria-controls',pane.id);pane.setAttribute('role','tabpanel');pane.setAttribute('aria-labelledby',tab.id);pane.tabIndex=0;pane.append(body);tab.dataset.tab=key;tabs.append(tab);bodies.push([key,tab,pane]);
  tab.addEventListener('click',()=>{o.setTab(key);show();});}
 const show=()=>{const current=bodies.some(([key])=>key===o.tab())?o.tab():'overview';for(const [key,tab,pane] of bodies){const on=key===current;tab.setAttribute('aria-selected',String(on));tab.tabIndex=on?0:-1;pane.hidden=!on;}};
 tabs.addEventListener('keydown',e=>{const i=Math.max(0,bodies.findIndex(([key])=>key===o.tab())),move={ArrowRight:1,ArrowLeft:-1,Home:-i,End:bodies.length-1-i}[e.key];if(move===undefined)return;e.preventDefault();o.setTab(bodies[(i+move+bodies.length)%bodies.length][0]);show();bodies.find(([key])=>key===o.tab())[1].focus();});
 show();panel.append(tabs,...bodies.map(([,,pane])=>pane));
 const explore=button('Explore this family →','atlas-explore');explore.addEventListener('click',()=>o.explore(id));panel.append(explore);
}
window.GenealogyPersonPanel=personPanel;

window.GenealogyAtlas=function atlas(output,menu,h){
 const {el,people,personBy,name}=h,A=h.data.site?.atlas||{},groups=A.groups||[],kids=A.kids||{},beside=A.beside||{};
 if(!people.length){output.append(h.empty('No public people available to draw.'));return {zoom(){},fit(){},dispose(){}};}
 const hash=new URLSearchParams(location.hash.slice(1)),pick=(key,value)=>MODES[key].some(([v])=>v===value)?value:MODES[key][0][0];
 const state=savedState||{colour:pick('colour',hash.get('colour')),arrange:pick('arrange',hash.get('arrange')),show:pick('show',hash.get('show')),born:Number(hash.get('born'))||null,k:1,cx:0,cy:0,tools:false,tab:'overview',selected:null};
 savedState=state;
 if(hash.get('view')==='all'){
  if(hash.get('filter')==='grandparents')state.show='grandparents';
  if(hash.get('layout')==='gen')state.arrange='generation';
  if(hash.get('colour')==='branch')state.colour='family';
 }
 const {parents,children,partners}=h.kin(),nodes=new Map;
 const dna=new Map(),placementNotes=new Map(),branchIndex=new Map(),branchPaths=new Map();
 for(const branch of window.GENEALOGY_BRANCHES||[]){
  branchIndex.set(branch.id,branch);
  for(const [pid,,,note] of branch.people){
   dna.set(pid,branch);
   if(note)placementNotes.set(pid,note);
  }
 }
 // Cache the published path once per branch for the search and directory.
 function placement(id){
  const branch=dna.get(id);
  if(!branchPaths.has(branch.id)){
   const path=[];
   for(let b=branch;b && path.length<branchIndex.size;b=branchIndex.get(b.parent))path.push(b.name);
   branchPaths.set(branch.id,path.reverse().join(' → '));
  }
  return {branch:branch.name,branchPath:branchPaths.get(branch.id),note:placementNotes.get(id)||''};
 }
 state.markers ??= hash.get('markers')!=='off';
 state.region ??= hash.get('geo')||'';
 state.split ??= hash.get('split')!=='0'&&hash.get('colour-mode')!=='first';

 // Layout: each group a sector as wide as its share of the people; within it every person has a span of
 // slots, a parent centred over their children and a partner beside them (site.py's atlas_forest).
 const gap=Math.min(.014,TAU*.2/Math.max(1,groups.length)),usable=TAU-gap*groups.length,total=groups.reduce((s,g)=>s+g[2],0)||1;
 // A person's slots, worked out once each; the trail stops a loop of parent links.
 const spans=new Map,span=(id,trail=new Set)=>{if(trail.has(id))return 0;if(!spans.has(id)){trail.add(id);const n=(kids[id]||[]).reduce((s,k)=>s+span(k,trail),0);trail.delete(id);spans.set(id,Math.max(n,1+(beside[id]||[]).length));}return spans.get(id);};
 const sectors=[];let angle=-Math.PI/2;
 groups.forEach(([title,roots,size,anchor],gi)=>{const width=usable*size/total,sector={title,size,anchor,a0:angle,a1:angle+width,gi,members:[]};
  const slots=roots.reduce((s,id)=>s+span(id),0)||1,slot=width/slots;let at=angle;
  const place=(id,start,gen,trail)=>{if(nodes.has(id)||trail.has(id)||!personBy.has(id))return 0;trail=new Set(trail).add(id);
   const mates=(beside[id]||[]).filter(m=>personBy.has(m)&&!nodes.has(m)),own=(kids[id]||[]).filter(k=>personBy.has(k)&&!trail.has(k));
   const inner=own.reduce((s,k)=>s+span(k),0),width=Math.max(inner,1+mates.length),centre=start+(width-mates.length)/2*slot;
   nodes.set(id,{id,p:personBy.get(id),angle:centre,gen,sector});sector.members.push(id);
   mates.forEach((m,i)=>{nodes.set(m,{id:m,p:personBy.get(m),angle:centre+(i+1)*slot,gen,sector});sector.members.push(m);});
   let x=start+(width-inner)/2*slot;for(const k of own)x+=place(k,x,gen+1,trail)*slot;return width;};
  for(const id of roots)at+=place(id,at,0,new Set)*slot;
  angle+=width+gap;sectors.push(sector);});
 // Anyone the layout did not reach (a person the build placed in no group) still gets a place, at the last sector's end.
 for(const p of people)if(!nodes.has(p.id)){const s=sectors[sectors.length-1];nodes.set(p.id,{id:p.id,p,angle:s?s.a1:0,gen:0,sector:s||null});s?.members.push(p.id);}
 const all=[...nodes.values()];

 // Years: the birth (or baptism) year; else one read from the person's other events or their relatives'
 // years, drawn hollow as an estimate; with none at all, the person sits on the "no dates" ring.
 const YEARLY=['birth','birt','baptism','christening'],OFFSET={death:-60,burial:-60,marriage:-25};
 const personalEvents=n=>h.preferredEvents(n.p).filter(e=>!e.non_principal_ids?.includes(n.id));
 for(const n of all){const ev=personalEvents(n);let y=null;for(const kind of YEARLY){const e=ev.find(x=>x.kind===kind&&h.year(x.date)!==null);if(e){y=h.year(e.date);break;}}
  if(y===null){const dated=ev.map(e=>[h.year(e.date),e.kind]).filter(([v])=>v!==null).sort((a,b)=>a[0]-b[0]);if(dated.length){y=dated[0][0]+(OFFSET[dated[0][1]]??-30);n.est=true;}}n.year=y;}
 const estimate=(x,offset)=>{const birth=nodes.get(x.id)?.year;return birth==null?null:birth+offset;};
 for(let pass=0;pass<8;pass++){let changed=false;for(const n of all){if(n.year!==null)continue;const ys=[...(parents.get(n.id)||[]).map(x=>estimate(x,28)),...(children.get(n.id)||[]).map(x=>estimate(x,-28)),...(partners.get(n.id)||[]).map(x=>nodes.get(x.id)?.year)].filter(v=>Number.isFinite(v));
  if(ys.length){n.year=Math.round(ys.reduce((a,b)=>a+b,0)/ys.length);n.est=true;changed=true;}}if(!changed)break;}
 const years=all.map(n=>n.year).filter(v=>v!==null),lo=years.length?Math.floor(Math.min(...years)/10)*10:0,hi=years.length?Math.max(lo+10,Math.ceil(Math.max(...years)/10)*10):10,maxGen=Math.max(1,...all.map(n=>n.gen));
 if(state.born!==null&&(state.born<lo||state.born>=hi))state.born=null;

 if(!('minimum' in state)){
  const start=Number(hash.get('bornFrom'));
  state.minimum=start>lo&&start<=hi?start:null;
  if(state.minimum!==null&&state.born!==null&&state.minimum>state.born)[state.minimum,state.born]=[state.born,state.minimum];
  state.sex=['M','F','unknown'].includes(hash.get('sex'))?hash.get('sex'):'';
  state.surname=hash.get('surname')||'';state.location=hash.get('location')||'';
 }
 for(const n of all){
  const recorded=(n.p.names||[]).find(r=>r.kind==='birth'&&r.surname)?.surname;
  n.surname=h.fold(recorded||h.surnameOf(n.p)||'');
 }

 // Colour categories, most common first; the swatch list names them with their counts.
 const BEST=['documented','probable','possible','unassessed'],family=r=>h.FAMILY[h.GRADES[r?.grade]?h.data.site?.grade_confidence?.[r.grade]:String(r?.confidence||'unknown')]||'unassessed';
 const firstPlace=n=>{const ev=personalEvents(n),e=YEARLY.map(k=>ev.find(x=>x.kind===k&&h.placeBy.has(x.place_id))).find(Boolean)||ev.find(x=>h.placeBy.has(x.place_id));return e?h.placeBy.get(e.place_id):null;};
 for(const n of all){const place=firstPlace(n);n.country=place?h.regionOfPlace(place)||'Location unknown':'Location unknown';const end=personalEvents(n).find(e=>['death','deat','burial'].includes(e.kind)&&h.placeBy.has(e.place_id));n.end=end?h.regionOfPlace(h.placeBy.get(end.place_id)):null;n.family=h.canonical(h.surnameOf(n.p))||'No surname recorded';
  const fams=(parents.get(n.id)||[]).map(x=>family(x.r));n.evidence=BEST.find(f=>fams.includes(f))||(fams.length?'unassessed':'none');}
 const journeys=all.some(n=>n.end&&n.end!==n.country);
 const categories={};
 for(const key of ['country','family']){const counts=new Map;for(const n of all)counts.set(n[key],(counts.get(n[key])||0)+1);const ranked=[...counts].sort((a,b)=>b[1]-a[1]||String(a[0]).localeCompare(String(b[0])));
  const ends=new Map();
  if(key==='country'&&journeys)for(const n of all)if(n.end)ends.set(n.end,(ends.get(n.end)||0)+1);
  // A place can first appear as someone's final destination. Give it a
  // stable colour and a legend entry even when no one was born there.
  for(const [place] of [...ends].sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0])))
   if(!counts.has(place))ranked.push([place,0]);
  const shown=ranked.slice(0,PALETTE.length), rest=ranked.slice(PALETTE.length);
  const colour=new Map(shown.map(([place],i)=>[place,PALETTE[i]]));
  const legend=shown.map(([place,n])=>[place,n,colour.get(place),ends.get(place)||0]);
  if(rest.length)legend.push(['Other',rest.reduce((sum,[,n])=>sum+n,0),OTHER,
    rest.reduce((sum,[place])=>sum+(ends.get(place)||0),0)]);
  categories[key]={colour:place=>colour.get(place)||OTHER,legend};
 }
 {const colour=new Map(EVIDENCE.map(([k,,c])=>[k,c]));categories.evidence={colour:v=>colour.get(v),legend:EVIDENCE.map(([k,label,c])=>[label,all.filter(n=>n.evidence===k).length,c]).filter(([,c])=>c)};}
 const colourOf=n=>research.colour(n.id)||categories[state.colour].colour(n[state.colour]);
 const regions=[...new Set(all.map(n=>n.country))].sort((a,b)=>a.localeCompare(b));
 state.region=regions.find(r=>h.fold(r)===h.fold(state.region))||'';
 const grand=new Set(all.filter(n=>(children.get(n.id)||[]).some(c=>(children.get(c.id)||[]).length)).map(n=>n.id));

 // ---- Markup: heading, tools, the stage with its overlays, the person panel and the keys.
 const section=el('section',undefined,'atlas'),uid='atlas';section.setAttribute('aria-labelledby',`${uid}-heading`);section.dataset.atlas='';
 const intro=el('div',undefined,'atlas-intro'),heading=el('h2','Every person, room to explore');heading.id=`${uid}-heading`;
 const lead=el('p',`Time runs outward from ${lo}. Drag the year slider to watch the families grow.`,'hint');intro.append(el('p','The whole tree','eyebrow'),heading,lead);
 const bar=el('div',undefined,'atlas-bar'),search=el('input'),searchLabel=el('label');search.type='search';search.id=`${uid}-search`;search.setAttribute('autocomplete','off');search.placeholder='Search within the family tree';searchLabel.htmlFor=search.id;searchLabel.className='sr-only';searchLabel.textContent='Search within the family tree';
 if(dna.size)search.placeholder='Find a person, place, ID or Y-DNA branch';
 const searchWrap=el('div',undefined,'atlas-search');searchWrap.append(searchLabel,search);
 const toolsButton=el('button','Filters & tools');
 const tools=el('div',undefined,'atlas-tools');tools.id=`${uid}-tools`;toolsButton.setAttribute('aria-controls',tools.id);
 bar.append(searchWrap,toolsButton);
 const results=el('div',undefined,'atlas-results'),resultStatus=el('p','','meta'),resultList=el('ul');resultStatus.setAttribute('role','status');results.append(resultStatus,resultList);
 // The year slider and its Play button.
 const slider=el('input'),sliderId=`${uid}-born`,sliderLabel=el('label','Born by'),sliderValue=el('output'),play=el('button','Play'),allYears=el('button','All');
 slider.type='range';slider.id=sliderId;slider.min=String(lo);slider.max=String(hi);slider.step='1';sliderLabel.htmlFor=sliderId;sliderValue.htmlFor=sliderId;play.setAttribute('aria-pressed','false');play.dataset.atlasPlay='';
 const yearRow=el('div',undefined,'atlas-row atlas-years');yearRow.append(sliderLabel,slider,sliderValue,play,allYears);tools.append(yearRow);
 const choices={};
 for(const [key,label] of [['show','Show'],['arrange','Arrange by'],['colour','Colour']]){const row=el('div',undefined,'atlas-row'),tag=el('span',label,'atlas-row-label');tag.id=`${uid}-${key}-label`;row.setAttribute('role','group');row.setAttribute('aria-labelledby',tag.id);row.append(tag);
  choices[key]=MODES[key].map(([value,words])=>{const b=el('button',words);b.dataset.atlasChoice=`${key}:${value}`;b.addEventListener('click',()=>{state[key]=value;refresh();});row.append(b);return [value,b];});tools.append(row);}
 const options=el('div',undefined,'atlas-row atlas-options');
 const region=el('select');region.add(new Option('All regions',''));
 for(const r of regions)region.add(new Option(r,r));
 const regionLabel=el('label','Country or region ');regionLabel.append(region);options.append(regionLabel);
 region.onchange=()=>{state.region=region.value;refresh();fit();};
 const toggle=(label,key)=>{
  const b=el('button',label);b.type='button';b.setAttribute('aria-pressed',String(state[key]));
  b.onclick=()=>{state[key]=!state[key];b.setAttribute('aria-pressed',String(state[key]));refresh();};
  options.append(b);return b;
 };
 const pins=dna.size&&toggle('◆ DNA markers','markers');
 const splitButton=journeys&&toggle('Split birth and death colours','split');
 const colourBox=el('div',undefined,'atlas-colour-controls'),colourMode=el('select');
 colourMode.id=uid+'-colour-mode';
 const modeLabel=el('label','Colour by');modeLabel.htmlFor=colourMode.id;
 colourMode.add(new Option('Birth → death','journeys'));
 colourMode.add(new Option('Birth / first place','first'));
 colourMode.options[0].disabled=!journeys;
 colourMode.onchange=()=>{state.split=colourMode.value==='journeys';sync();schedule();};
 const colourHelp=el('button','?'),keyText=el('p',undefined,'atlas-colour-note');
 colourHelp.type='button';colourHelp.setAttribute('aria-label','How place colours work');
 keyText.id=uid+'-colour-note';keyText.hidden=true;
 colourHelp.setAttribute('aria-controls',keyText.id);colourHelp.setAttribute('aria-expanded','false');
 const explain=show=>{keyText.hidden=!show;colourHelp.setAttribute('aria-expanded',String(show));};
 colourHelp.onclick=()=>explain(keyText.hidden);
 colourBox.onkeydown=e=>{if(e.key==='Escape'&&!keyText.hidden){e.stopPropagation();explain(false);colourHelp.focus();}};
 colourBox.append(modeLabel,colourMode,colourHelp,keyText);
 tools.append(options);
 // Restrict dates to years taken from a birth or baptism. The atlas
 // still draws its hollow estimates when neither bound is set.
 const lower=el('input'),lowerLabel=el('label','Born from'),lowerValue=el('span');
 lower.type='range';lower.id=uid+'-from';lower.min=String(lo);lower.max=String(hi);lower.step='1';
 lowerLabel.htmlFor=lower.id;
 const lowerRow=el('div',undefined,'atlas-row atlas-years');
 lowerRow.append(lowerLabel,lower,lowerValue);
 tools.prepend(lowerRow);
 const quickTime=el('div',undefined,'atlas-quick-time');
 const {field,pager,download,anchor,select:optionsMenu}=window.GenealogyReader;
 const peopleRow=el('div',undefined,'atlas-row atlas-criteria');
 const sex=optionsMenu([['','Any'],['M','Male'],['F','Female'],['unknown','Not recorded']]);
 sex.name='atlas-sex';
 const surname=el('input');surname.type='search';surname.name='atlas-surname';
 surname.placeholder=h.data.site.catalogue_surname||'Any surname';
 const locationSearch=el('input');locationSearch.type='search';locationSearch.name='atlas-place';
 locationSearch.placeholder='Town, county or country';
 const locationCount=el('p','','meta');locationCount.setAttribute('role','status');
 const resetFilters=el('button','Clear filters');resetFilters.type='button';
 peopleRow.append(field('Birth surname',surname),field('Sex',sex),field('Families with a recorded place',locationSearch),resetFilters);
 tools.append(peopleRow,locationCount);
 const words=text=>h.fold(text||'').replace(/[^\p{L}\p{N}]+/gu,' ').trim();
 const component=n=>n.sector?.anchor||n.id;
 let matching=null,foundPeople=0,surnameTerm=h.fold(state.surname.trim());
 function locate(){
  const term=words(state.location);
  matching=null;foundPeople=0;surnameTerm=h.fold(state.surname.trim());
  if(!term)return;
  matching=new Set();
  for(const n of all){
   if(!n.placeWords){
    const ids=new Set([...(A.record_places?.[n.id]||[]),...h.pe(n.p).map(e=>e.place_id)]);
    n.placeWords=[...ids].map(id=>h.placeBy.get(id)).filter(Boolean)
     .map(p=>' '+words(p.name+' '+(p.region||''))+' ');
   }
   if(n.placeWords.some(place=>place.includes(' '+term+' '))){matching.add(component(n));foundPeople++;}
  }
 }
 function clearCriteria(){
  research.reset();
  state.minimum=state.born=null;state.sex=state.location=state.surname=state.region='';state.show='all';locate();
 }
 function syncCriteria(){
  lower.value=String(state.minimum??lo);lowerValue.textContent=state.minimum===null?'any':String(state.minimum);
  lower.setAttribute('aria-valuetext',state.minimum===null?'No lower limit':String(state.minimum));
  if (surname.value!==state.surname)surname.value=state.surname;
  if (locationSearch.value!==state.location)locationSearch.value=state.location;
  sex.value=state.sex;
  locationCount.hidden=!matching;
  if(matching)locationCount.textContent=h.plural(foundPeople,'person')+' matched the place. '+h.plural(matching.size,'family group')+' included before other filters.';
 }
 sex.onchange=()=>{state.sex=sex.value;refresh();};
 surname.oninput=()=>{state.surname=surname.value;surnameTerm=h.fold(state.surname.trim());refresh();};
 locationSearch.oninput=()=>{state.location=locationSearch.value;locate();refresh();};
 resetFilters.onclick=()=>{stopPlay();clearCriteria();refresh();fit();};
 lower.oninput=()=>{
  stopPlay();
  state.minimum=+lower.value<=lo?null:+lower.value;
  if(state.minimum!==null&&state.born!==null&&state.born<state.minimum)state.born=state.minimum===hi?null:state.minimum;
  refresh();
 };
 locate();

 const actions=el('details',undefined,'atlas-export');
 actions.append(el('summary','Export atlas and data'));
 const png=el('button','Download atlas image');png.type='button';
 png.onclick=()=>canvas.toBlob(blob=>{
  if(!blob)return;
  const url=URL.createObjectURL(blob),a=el('a');a.download='family-atlas.png';a.href=url;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 });
 actions.append(png);
 if(!h.portable){
  const offline=el('button','Download interactive atlas'),status=el('span','','meta');
  offline.type='button';status.setAttribute('role','status');
  offline.onclick=async()=>{
   offline.disabled=true;
   status.textContent='Preparing the offline atlas…';
   try{
    const encoded=await window.GenealogyReader.loadScript('data/portable-atlas','GENEALOGY_PORTABLE_ATLAS',v=>typeof v==='string');
    const binary=atob(encoded),bytes=new Uint8Array(binary.length);
    for(let i=0;i<bytes.length;i++)bytes[i]=binary.charCodeAt(i);
    if(typeof DecompressionStream==='undefined'){
     download('family-atlas.html.gz',bytes,'application/gzip');
     status.textContent='Uncompress the downloaded file to open the atlas.';
    }else{
     const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
     download('family-atlas.html',await new Response(stream).blob(),'text/html;charset=utf-8');
     status.textContent='Open the downloaded HTML file to explore the family tree offline.';
    }
   }catch{status.textContent='The offline atlas could not be prepared. Check that the download folder is available and try again.';}
   finally{offline.disabled=false;}
  };
  actions.append(offline,status);
 }
 if(!h.portable)for(const [file,title] of [['public-tree.ged','Public tree · GEDCOM'],['site.csv','Research · CSV'],['site.json','Research · JSON']]){
  const a=el('a',title);a.href=h.prefix+'data/'+file;a.download=file;actions.append(a);
 }
 const readable=el('a','Readable family list');readable.href=h.prefix+'family-list.html';readable.className='atlas-readable';
 if(!h.portable)bar.append(readable);
 bar.append(actions);
 const swatches=el('ul',undefined,'atlas-swatches');swatches.setAttribute('aria-label','Colour key');tools.append(swatches);
 const layout=el('div',undefined,'atlas-layout'),stage=el('div',undefined,'atlas-stage'),canvas=el('canvas');canvas.tabIndex=0;canvas.setAttribute('role','img');canvas.dataset.atlasCanvas='';
 const help=el('p','Drag to pan, scroll or pinch to zoom. Select a dot to read about a person. At the overview, select a shaded area or use the Family directory to focus on one group. Arrow keys pan, + and − zoom, 0 fits the tree and Escape clears the selection.','hint');help.id=`${uid}-help`;canvas.setAttribute('aria-describedby',help.id);
 const pad=el('div',undefined,'atlas-pad');pad.setAttribute('role','group');pad.setAttribute('aria-label','Move the view');
 for(const [text,label,dx,dy] of [['↑','Move up',0,1],['←','Move left',1,0],['↓','Move down',0,-1],['→','Move right',-1,0]]){const b=el('button',text);b.setAttribute('aria-label',label);b.dataset.move=label.split(' ')[1];b.addEventListener('click',()=>pan(dx*90,dy*90));pad.append(b);}
 const zoomBar=el('div',undefined,'atlas-zoom'),minus=el('button','−'),level=el('button','100%'),plus=el('button','+'),fitButton=el('button','Fit');zoomBar.setAttribute('role','group');zoomBar.setAttribute('aria-label','Zoom');
 minus.setAttribute('aria-label','Zoom out');plus.setAttribute('aria-label','Zoom in');level.setAttribute('aria-label','Zoom level 100%: return to 100%');fitButton.setAttribute('aria-label','Fit the whole tree');level.dataset.atlasZoom='';zoomBar.append(minus,level,plus,fitButton);
 const mini=el('canvas',undefined,'atlas-minimap');mini.setAttribute('aria-hidden','true');mini.width=mini.height=0;
 const hint=el('div',undefined,'atlas-hover');
 hint.hidden=true;hint.setAttribute('aria-hidden','true');
 stage.append(canvas,pad,zoomBar,mini,hint,quickTime,colourBox);
 const panel=el('aside',undefined,'atlas-panel');panel.hidden=true;panel.dataset.atlasPanel='';panel.setAttribute('aria-labelledby',`${uid}-person`);
 layout.append(stage,panel);
 const count=el('p','','atlas-count');
 const lines=el('ul',undefined,'atlas-lines');for(const [cls,words] of [['parent','Parent relationship'],['uncertain','Possible or unassessed parent link'],['partner','Partners / co-parents'],['estimate','Hollow dot: birth year estimated']]){const li=el('li'),mark=el('span',undefined,`atlas-line atlas-line-${cls}`);mark.setAttribute('aria-hidden','true');li.append(mark,words);lines.append(li);}
 if(dna.size)lines.append(el('li','◆ Published DNA placement','dna-key'));
 const announce=el('p','','sr-only');announce.setAttribute('role','status');
 section.append(intro,bar,results,tools,layout,count,lines,help,announce);output.append(section);

 // ---- Drawing.
 const ctx=canvas.getContext('2d'),mctx=mini.getContext?.('2d');
 if(!ctx){stage.replaceChildren(h.empty('Canvas drawing is unavailable in this browser. The readable family list below names every family.'));return {zoom(){},fit(){},dispose(){}};}
 let width=0,height=0,scale=1,tx=0,ty=0,frame=0,dead=false,shown=all,matches=null,playing=0;
 const radius=n=>state.arrange==='generation'?R0+n.gen/maxGen*(R1-R0):n.year===null?R1+6:R0+(n.year-lo)/(hi-lo)*(R1-R0);
 const visible=n=>research.allows(n.id)&&(!scope.size||scope.has(n.id))&&(!state.region||n.country===state.region)&&
  (!state.sex||(n.p.sex||'unknown')===state.sex)&&(!surnameTerm||n.surname===surnameTerm)&&
  (!matching||matching.has(component(n)))&&
  ((state.minimum===null&&state.born===null)||(!n.est&&n.year!==null&&n.year>=(state.minimum??lo)&&n.year<=(state.born??hi)))&&
  (state.show!=='grandparents'||grand.has(n.id));
 const cut=()=>state.born===null?hi:state.born;
 // A pan or zoom changes the camera, not the people or the links between them.
 const counts=new Map(),on=new Set(),solid=new Map(),dotted=new Map(),couples=[],miniDots=new Map();
 let overviewNames=[];
 function positions(){
  clearHover();
  for(const n of all){const r=radius(n);n.r=r;n.x=Math.cos(n.angle)*r;n.y=Math.sin(n.angle)*r;}
  shown=all.filter(visible);
  // Interleave the families so the first large group cannot take every label.
  overviewNames=[];
  if(shown.length<=100){
   const order=new Map(),rounds=[];
   for(const n of shown){
    const index=order.get(n.sector)||0;
    (rounds[index]??=[]).push(n);
    order.set(n.sector,index+1);
   }
   overviewNames=rounds.flat();
  }
  counts.clear();on.clear();solid.clear();dotted.clear();couples.length=0;miniDots.clear();
  for(const n of shown){
   counts.set(n.sector,(counts.get(n.sector)||0)+1);
   on.add(n.id);
   n.ink=colourOf(n);
   if(!miniDots.has(n.ink))miniDots.set(n.ink,[]);
   miniDots.get(n.ink).push(n);
  }
  for(const n of shown){
   for(const {id,r} of parents.get(n.id)||[])if(on.has(id)){
    const batch=h.firm(r)?solid:dotted;
    if(!batch.has(n.ink))batch.set(n.ink,[]);
    batch.get(n.ink).push([nodes.get(id),n]);
   }
   for(const {id} of partners.get(n.id)||[])if(id>=n.id&&on.has(id))couples.push([n,nodes.get(id)]);
  }
 }
 function view(){width=stage.clientWidth||800;height=stage.clientHeight||560;scale=fitScale()*state.k;tx=width/2-state.cx*scale;ty=height/2-state.cy*scale;}
 const step=hi-lo>300?100:hi-lo>120?50:hi-lo>50?25:10;
 function paint(){frame=0;if(dead)return;view();const dpr=Math.min(window.devicePixelRatio||1,2);if(canvas.width!==Math.round(width*dpr)||canvas.height!==Math.round(height*dpr)){canvas.width=Math.round(width*dpr);canvas.height=Math.round(height*dpr);}
  ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,width,height);ctx.save();ctx.translate(tx,ty);ctx.scale(scale,scale);const px=1/scale;
  // Sector tints, then the time or generation rings.
  const focused=state.line==='family'?nodes.get(state.focus)?.sector:null;
  const tint=Math.min(1,Math.max(0,2.8-state.k));
  if(tint)for(const s of sectors){
   if(!counts.has(s))continue;
   const active=s===hoverSector||s===focused;
   ctx.beginPath();ctx.arc(0,0,R1+4,s.a0,s.a1);ctx.arc(0,0,R0,s.a1,s.a0,true);ctx.closePath();
   ctx.globalAlpha=tint*(active ? .17 : .07);ctx.fillStyle=dominant(s);ctx.fill();
   if(active){ctx.globalAlpha=tint*.65;ctx.strokeStyle=dominant(s);ctx.lineWidth=1.2*px;ctx.stroke();}
   ctx.globalAlpha=1;
  }
  ctx.strokeStyle='#d9dbcf';ctx.lineWidth=px;ctx.setLineDash([]);
  const rings=state.arrange==='generation'?Array.from({length:maxGen+1},(_,g)=>[R0+g/maxGen*(R1-R0),`Generation ${g+1}`]):Array.from({length:Math.floor((hi-lo)/step)+1},(_,i)=>[R0+i*step/(hi-lo)*(R1-R0),String(lo+i*step)]);
  for(const [r] of rings){ctx.beginPath();ctx.arc(0,0,r,0,TAU);ctx.stroke();}
  if(state.arrange==='year'&&state.born!==null){ctx.strokeStyle='#a88742';ctx.lineWidth=1.5*px;ctx.setLineDash([4*px,3*px]);ctx.beginPath();ctx.arc(0,0,radius({year:state.born}),0,TAU);ctx.stroke();ctx.setLineDash([]);}
  // Parent links, batched by colour: solid when documented or probable, dotted and faint otherwise.
  const sel=state.selected&&nodes.get(state.selected);
  for(const batches of [solid,dotted]){
   const certain=batches===solid;
   ctx.lineWidth=(certain?1.1:.9)*px;ctx.setLineDash(certain?[]:[1.5*px,2.5*px]);ctx.globalAlpha=matches?.12:certain?.55:.4;
   for(const [c,pairs] of batches){ctx.strokeStyle=c;ctx.beginPath();for(const [a,b] of pairs)curve(a,b);ctx.stroke();}}
  ctx.globalAlpha=matches?.15:.7;ctx.strokeStyle='#a88742';ctx.lineWidth=px;ctx.setLineDash([4*px,3*px]);ctx.beginPath();
  for(const [n,b] of couples){ctx.moveTo(n.x,n.y);ctx.lineTo(b.x,b.y);}ctx.stroke();ctx.setLineDash([]);ctx.globalAlpha=1;
  // The selected person's own links, drawn over the rest.
  if(sel&&on.has(sel.id)){ctx.strokeStyle='#193e32';ctx.lineWidth=2.2*px;ctx.beginPath();for(const {id} of parents.get(sel.id)||[])if(on.has(id))curve(nodes.get(id),sel);for(const {id} of children.get(sel.id)||[])if(on.has(id))curve(sel,nodes.get(id));ctx.stroke();
   ctx.setLineDash([4*px,3*px]);ctx.beginPath();for(const {id} of partners.get(sel.id)||[])if(on.has(id)){const b=nodes.get(id);ctx.moveTo(sel.x,sel.y);ctx.lineTo(b.x,b.y);}ctx.stroke();ctx.setLineDash([]);}
  // Dots, batched by colour; an estimated year is a ring, a search miss is faded.
  const dot=Math.max(2.8,Math.min(5,2.8*Math.sqrt(state.k)))*px,batches=new Map;
  for(const n of shown){const x=n.x*scale+tx,y=n.y*scale+ty;if(x<-20||y<-20||x>width+20||y>height+20)continue;const key=n.ink+(n.est||n.year===null?'o':'f')+(matches&&!matches.has(n.id)?'d':'');if(!batches.has(key))batches.set(key,[]);batches.get(key).push(n);}
  for(const [key,list] of batches){const c=key.slice(0,7),hollow=key[7]==='o';ctx.globalAlpha=key.endsWith('d')?.18:1;ctx.beginPath();for(const n of list){ctx.moveTo(n.x+dot,n.y);ctx.arc(n.x,n.y,dot,0,TAU);}if(hollow){ctx.strokeStyle=c;ctx.lineWidth=1.2*px;ctx.fillStyle='#fffef9';ctx.fill();ctx.stroke();}else{ctx.fillStyle=c;ctx.fill();}}ctx.globalAlpha=1;
  if(!state.marks.length&&state.split&&state.colour==='country'){
   for(const n of shown)if(n.end&&n.end!==n.country){
    ctx.beginPath();ctx.moveTo(n.x,n.y);ctx.arc(n.x,n.y,dot,-Math.PI/2,Math.PI/2);ctx.closePath();
    ctx.globalAlpha=matches&&!matches.has(n.id)?.18:1;
    if(n.est||n.year===null){
     ctx.beginPath();ctx.arc(n.x,n.y,dot,-Math.PI/2,Math.PI/2);
     ctx.lineWidth=1.2*px;ctx.strokeStyle=categories.country.colour(n.end);ctx.stroke();
    }else{ctx.fillStyle=categories.country.colour(n.end);ctx.fill();}
    ctx.globalAlpha=1;
   }
  }
  if(state.markers&&dna.size){
   const radius=dot+4*px;
   ctx.fillStyle='#713f67';ctx.strokeStyle='#fffef9';ctx.lineWidth=1.5*px;
   for(const n of shown)if(dna.has(n.id)){
    ctx.beginPath();ctx.moveTo(n.x,n.y-radius);ctx.lineTo(n.x+radius,n.y);ctx.lineTo(n.x,n.y+radius);
    ctx.lineTo(n.x-radius,n.y);ctx.closePath();ctx.fill();ctx.stroke();
   }
  }
  if(sel&&on.has(sel.id)){ctx.beginPath();ctx.arc(sel.x,sel.y,dot+4*px,0,TAU);ctx.strokeStyle='#193e32';ctx.lineWidth=2*px;ctx.stroke();}
  // The rim: one band per family group, in the colour most of its people share.
  for(const s of sectors){ctx.beginPath();ctx.arc(0,0,R1+RIM*.75,s.a0,s.a1);ctx.strokeStyle=dominant(s);ctx.lineWidth=RIM*(s===hoverSector||s===focused ? .72 : .5);ctx.globalAlpha=counts.has(s) ? .85 : .15;ctx.stroke();ctx.globalAlpha=1;}
  ctx.restore();
  // Text in screen pixels: ring years, the centre, group names round the rim and people's names.
  ctx.font='11px system-ui,sans-serif';ctx.textBaseline='middle';ctx.lineJoin='round';const boxes=[];
  const label=(text,x,y,{align='left',colour='#233b32',weight='',force=false}={})=>{
   if(!force&&(x<0||x>width||y<8||y>height-8))return false;
   ctx.font=`${weight}11px system-ui,sans-serif`;const w=ctx.measureText(text).width,x0=align==='right'?x-w:align==='center'?x-w/2:x,box=[x0-2,y-8,x0+w+2,y+8];
   if(!force&&(x0<0||x0+w>width||y<8||y>height-8||boxes.some(b=>b[0]<box[2]&&box[0]<b[2]&&b[1]<box[3]&&box[1]<b[3])))return false;boxes.push(box);ctx.textAlign='left';if(weight==='700 '){ctx.fillStyle='rgba(255,254,249,.96)';ctx.strokeStyle='#193e32';ctx.lineWidth=1;ctx.beginPath();ctx.rect(box[0]-3,box[1]-1,box[2]-box[0]+6,box[3]-box[1]+2);ctx.fill();ctx.stroke();}ctx.lineWidth=3;ctx.strokeStyle='rgba(255,254,249,.92)';ctx.strokeText(text,x0,y);ctx.fillStyle=colour;ctx.fillText(text,x0,y);return true;};
  const cx=tx,cy=ty;
  if(R0*scale>26){label(state.arrange==='generation'?`${maxGen+1} generations`:`${lo}–${cut()}`,cx,cy-7,{align:'center',weight:'600 ',force:true});label(h.plural(shown.length,'person'),cx,cy+8,{align:'center',colour:'#5b635a',force:true});}
  for(const [r,text] of rings)label(text,cx,cy-r*scale,{align:'center',colour:'#5b635a'});
  if(sel&&on.has(sel.id)){const near=[sel,...[...parents.get(sel.id)||[],...children.get(sel.id)||[],...partners.get(sel.id)||[]].map(x=>nodes.get(x.id)).filter(n=>n&&on.has(n.id))];for(const n of near)personLabel(n,n===sel);}
  for(const s of sectors){if(!counts.has(s))continue;const mid=(s.a0+s.a1)/2,r=(R1+RIM+8)*scale,x=cx+Math.cos(mid)*r,y=cy+Math.sin(mid)*r;if((s.a1-s.a0)*r<14&&s.gi>12)continue;label(rimText(s),x+(Math.cos(mid)<0?-4:4),y,{align:Math.cos(mid)<0?'right':'left',colour:'#193e32',weight:'600 '});}
  if(matches)for(const id of [...matches].slice(0,40)){const n=nodes.get(id);if(n&&on.has(id))personLabel(n);}
  // Sparse trees can show some names before zooming. Keep the rim and selection legible.
  const names=state.k>=2.2?shown:width>=620&&state.k>=1?overviewNames:[];
  const limit=state.k>=2.2?260:16;
  if(names.length){let drawn=0;for(const n of names){if(drawn>=limit)break;const x=n.x*scale+tx,y=n.y*scale+ty;if(x<0||y<0||x>width||y>height)continue;if(personLabel(n))drawn++;}}
  function personLabel(n,strong){const x=n.x*scale+tx,y=n.y*scale+ty,right=Math.cos(n.angle)>=0||n.r<R0*1.2;return label(`${name(n.p)}${n.year!==null?` · ${n.est?'c. ':''}${n.year}`:''}`,x+(right?9:-9),y,{align:right?'left':'right',weight:strong?'700 ':'',force:strong});}
  drawMini();}
 function curve(a,b){const m=(a.r+b.r)/2;ctx.moveTo(a.x,a.y);ctx.bezierCurveTo(Math.cos(a.angle)*m,Math.sin(a.angle)*m,Math.cos(b.angle)*m,Math.sin(b.angle)*m,b.x,b.y);}
 const dominantCache=new Map;
 function dominant(s){const key=s.gi+state.colour;if(!dominantCache.has(key)){const counts=new Map;for(const id of s.members){const v=nodes.get(id)[state.colour];counts.set(v,(counts.get(v)||0)+1);}const best=[...counts].sort((a,b)=>b[1]-a[1])[0];dominantCache.set(key,best?categories[state.colour].colour(best[0]):OTHER);}return dominantCache.get(key);}
 const rimText=s=>s.anchor&&personBy.has(s.anchor)?`${name(personBy.get(s.anchor))} · ${s.size.toLocaleString()}`:`${s.title.replace(/\s*\(.*\)$/,'')} · ${s.size.toLocaleString()}`;
 function drawMini(){if(!mctx||!mini.clientWidth)return;const size=mini.clientWidth,dpr=Math.min(window.devicePixelRatio||1,2);if(mini.width!==size*dpr){mini.width=mini.height=size*dpr;}
  const k=size/(2*(R1+RIM+20));mctx.setTransform(dpr,0,0,dpr,0,0);mctx.clearRect(0,0,size,size);mctx.save();mctx.translate(size/2,size/2);mctx.scale(k,k);
  for(const s of sectors){mctx.beginPath();mctx.arc(0,0,R1+RIM*.75,s.a0,s.a1);mctx.strokeStyle=dominant(s);mctx.lineWidth=RIM;mctx.stroke();}
  for(const [c,list] of miniDots){mctx.fillStyle=c;mctx.beginPath();for(const n of list){mctx.rect(n.x-5,n.y-5,10,10);}mctx.fill();}
  // The part of the tree in view.
  const x0=(0-tx)/scale,y0=(0-ty)/scale,x1=(width-tx)/scale,y1=(height-ty)/scale;mctx.strokeStyle='#193e32';mctx.lineWidth=2/k;mctx.strokeRect(x0,y0,x1-x0,y1-y0);mctx.restore();}
 const schedule=()=>{if(!frame&&!dead)frame=requestAnimationFrame(paint);};

 // ---- Moving about.
 function fitScale(){
  // Leave space outside the rim for family names, including beside the portable list.
  const diameter=width>=620?Math.min(width-180,Math.max(height*.82,height-110)):Math.min(width,height);
  return diameter/(2*(R1+RIM+70));
 }
 function zoom(factor,sx=width/2,sy=height/2){view();const k=Math.min(40,Math.max(.5,state.k*factor)),wx=(sx-tx)/scale,wy=(sy-ty)/scale,next=fitScale()*k;state.k=k;state.cx=wx-(sx-width/2)/next;state.cy=wy-(sy-height/2)/next;changed();}
 function pan(dx,dy){view();state.cx-=dx/scale;state.cy-=dy/scale;changed();}
 function fit(){state.k=1;state.cx=state.cy=0;changed();}
 function centreOn(n){view();state.k=Math.max(state.k,3);state.cx=n.x;state.cy=n.y;}
 function changed(){clearHover();updateDirectory();level.textContent=`${Math.round(state.k*100)}%`;level.setAttribute('aria-label',`Zoom level ${Math.round(state.k*100)}%: return to 100%`);schedule();}
 minus.addEventListener('click',()=>zoom(1/1.4));plus.addEventListener('click',()=>zoom(1.4));level.addEventListener('click',()=>{state.k=1;changed();});fitButton.addEventListener('click',fit);
 const pointers=new Map;let drag=null,pinch=null;
 let hoverFrame=0,hoverSector=null,point=null;
 // Use the drawing transform. Nearby people take precedence over the
 // family behind them, including when a filter hides other members.
 function hit(clientX,clientY){
  view();
  const rect=canvas.getBoundingClientRect(),x=(clientX-rect.left-tx)/scale,y=(clientY-rect.top-ty)/scale;
  let person=null,limit=(12/scale)**2;
  for(const n of shown){
   const distance=(n.x-x)**2+(n.y-y)**2;
   if(distance<limit){person=n;limit=distance;}
  }
  if(person)return {person};
  const radius=Math.hypot(x,y);
  if(state.k>=2.8||radius<R0||radius>R1+RIM+4/scale)return {};
  const theta=Math.atan2(y,x),angle=theta< -Math.PI/2?theta+TAU:theta;
  const sector=sectors.find(s=>angle>=s.a0&&angle<=s.a1);
  return sector?.anchor&&counts.has(sector)?{sector}:{};
 }
 function clearHover(){
  if(hoverFrame)cancelAnimationFrame(hoverFrame);
  hoverFrame=0;point=null;
  hint.hidden=true;canvas.classList.remove('atlas-hit');
  if(hoverSector){hoverSector=null;schedule();}
 }
 function previewHit(){
  hoverFrame=0;
  if(dead||!point)return;
  const {person,sector}=hit(...point);
  const active=sector||person?.sector||null;
  if(hoverSector!==active){hoverSector=active;schedule();}
  hint.hidden=!(person||sector);
  canvas.classList.toggle('atlas-hit',!hint.hidden);
  if(person)hint.textContent=[name(person.p),h.lifespan(person.p)].filter(Boolean).join(' · ');
  else if(sector)hint.textContent=sector.title+' · '+counts.get(sector).toLocaleString()+' shown · Show family';
 }
 canvas.addEventListener('pointerleave',clearHover);
 canvas.addEventListener('pointermove',e=>{
  if(pointers.size||e.buttons||e.pointerType==='touch'||playing)return;
  point=[e.clientX,e.clientY];
  if(!hoverFrame)hoverFrame=requestAnimationFrame(previewHit);
 });
 canvas.addEventListener('pointerdown',e=>{clearHover();pointers.set(e.pointerId,[e.clientX,e.clientY]);canvas.setPointerCapture(e.pointerId);if(pointers.size===2){const [a,b]=[...pointers.values()];pinch={d:Math.hypot(a[0]-b[0],a[1]-b[1]),k:state.k};drag=null;}else drag={x:e.clientX,y:e.clientY,cx:state.cx,cy:state.cy,moved:false};});
 canvas.addEventListener('pointermove',e=>{if(!pointers.has(e.pointerId))return;pointers.set(e.pointerId,[e.clientX,e.clientY]);
  if(pinch&&pointers.size===2){const [a,b]=[...pointers.values()],rect=canvas.getBoundingClientRect();zoom(pinch.k*Math.hypot(a[0]-b[0],a[1]-b[1])/pinch.d/state.k,(a[0]+b[0])/2-rect.left,(a[1]+b[1])/2-rect.top);return;}
  if(!drag)return;const dx=e.clientX-drag.x,dy=e.clientY-drag.y;if(Math.abs(dx)+Math.abs(dy)>4)drag.moved=true;if(drag.moved){view();state.cx=drag.cx-dx/scale;state.cy=drag.cy-dy/scale;schedule();}});
 const lift=e=>{
  const tap=drag&&!drag.moved&&pointers.size===1;
  pointers.delete(e.pointerId);if(pointers.size<2)pinch=null;
  if(tap&&e.type==='pointerup'){
   const {person,sector}=hit(e.clientX,e.clientY);
   if(person)select(person.id);
   else if(sector)focusFamily(sector);
  }
  drag=null;
 };
 canvas.addEventListener('pointerup',lift);canvas.addEventListener('pointercancel',lift);
 canvas.addEventListener('wheel',e=>{e.preventDefault();const rect=canvas.getBoundingClientRect();zoom(e.deltaY>0?1/1.15:1.15,e.clientX-rect.left,e.clientY-rect.top);},{passive:false});
 canvas.addEventListener('keydown',e=>{const keys={ArrowLeft:[60,0],ArrowRight:[-60,0],ArrowUp:[0,60],ArrowDown:[0,-60]};if(keys[e.key]){e.preventDefault();pan(...keys[e.key]);}else if(e.key==='+'||e.key==='='){e.preventDefault();zoom(1.4);}else if(e.key==='-'||e.key==='_'){e.preventDefault();zoom(1/1.4);}else if(e.key==='0'){e.preventDefault();fit();}else if(e.key==='Escape'&&state.selected){e.preventDefault();clear();}});
 const miniMove=e=>{if(!(e.buttons&1)&&e.type!=='pointerdown')return;const rect=mini.getBoundingClientRect(),k=rect.width/(2*(R1+RIM+20));state.cx=(e.clientX-rect.left-rect.width/2)/k;state.cy=(e.clientY-rect.top-rect.height/2)/k;schedule();};
 mini.addEventListener('pointerdown',miniMove);mini.addEventListener('pointermove',miniMove);
 const observer=typeof ResizeObserver==='function'?new ResizeObserver(schedule):null;observer?.observe(stage);

 // ---- The person panel: who, when and where, links out, then Overview, Family and Research tabs.
 function select(id,{centre=false,focus=false}={}){const n=nodes.get(id);if(!n)return;
  if(kind)closeDirectory(false);
  if(state.selected!==id&&state.selected)remember();
  state.selected=id;if(menu)h.selectPerson(menu,id);
  if(centre){
   if(scope.size&&!scope.has(id))setLine('','');
   if(!visible(n))clearCriteria();
   positions();centreOn(n);
  }
  fill(n);sync();changed();announce.textContent=`${name(n.p)} selected.`;if(focus)panel.querySelector('h3')?.focus();}
 function clear(){state.selected=null;if(menu)h.selectPerson(menu,'');panel.hidden=true;panel.replaceChildren();sync();schedule();announce.textContent='Selection cleared.';canvas.focus();}
 const button=(text,cls)=>{const b=el('button',text,cls);b.type='button';return b;};
 function fill(n){personPanel(panel,n.id,h,{uid:`${uid}-person`,tab:()=>state.tab,setTab:key=>{state.tab=key;},select:id=>select(id,{centre:true,focus:true}),selectLabel:who=>`Select ${who} in the atlas`,close:clear,explore:id=>h.open('branches',id)});}

 // ---- Controls and the address.
 function sync(){syncScope();updateDirectory();markFamily();syncPlacements?.();
  for(const [key,b] of placeOptions)b.setAttribute('aria-pressed',String(state.region===key));
  for(const key of Object.keys(choices))for(const [value,b] of choices[key])b.setAttribute('aria-pressed',String(state[key]===value));
  if(h.portable){
   const reading=state.arrange==='generation'?'Rings show generations. ':years.length?'Earlier records are near the centre. ':'';
   lead.textContent=reading+'Select a dot to read a profile.';
  }
  if(h.portable&&focusEarly){
   const active=state.born===cutoff;
   focusEarly.textContent=active?'Show all years':earliest+'–'+cutoff+' ↗';
   focusEarly.title=active?'Show all years':'Focus on early profiles through '+cutoff;
   listEarly.hidden=!active;
  }
  syncCriteria();region.value=state.region;slider.value=String(cut());sliderValue.textContent=state.born===null?'all years':String(state.born);allYears.disabled=state.born===null&&state.minimum===null;
  toolsButton.setAttribute('aria-expanded',String(state.tools));tools.hidden=!state.tools;
  quickTime.hidden=state.tools||!!h.portable;
  if(state.tools&&lowerRow.parentNode!==tools)tools.prepend(lowerRow,yearRow);
  if(!state.tools&&lowerRow.parentNode!==quickTime)quickTime.append(lowerRow,yearRow);
  const split=journeys&&state.split;
  colourBox.hidden=state.colour!=='country'||state.marks.length>0;
  colourMode.value=split?'journeys':'first';
  if(splitButton)splitButton.setAttribute('aria-pressed',String(split));
  keyText.textContent=split?'The left half marks birth or the first known place. The right half shows a different death or burial region. Counts show first and final places.':
    'Each colour marks a birth region or the first place recorded. Hollow dots have an estimated or unknown birth year.';
  const legend=research.legend()||categories[state.colour].legend;
  swatches.replaceChildren(...legend.flatMap(([words,n,c,finalCount])=>{
   const ends=split?finalCount:0;
   if(!n&&!ends)return [];
   const li=el('li'),sw=el('span',undefined,'atlas-swatch');
   sw.style.background=c;sw.setAttribute('aria-hidden','true');
   const count=ends?n.toLocaleString()+' first · '+ends.toLocaleString()+' final':n.toLocaleString();
   li.append(sw,words+' ',el('span',count,'meta'));return [li];
  }));
  const named=sectors.filter(s=>s.anchor).length;count.textContent=`${h.plural(shown.length,'person')} shown of ${all.length.toLocaleString()} · ${h.plural(named,'family group')} around the edge${sectors.length>named?', and those with no recorded relatives':''}`;
  canvas.setAttribute('aria-label',`Atlas of the whole tree: ${h.plural(shown.length,'person')} on rings by ${state.arrange==='generation'?'generation':`birth year from ${lo} to ${cut()}`}, coloured by ${state.colour}, in ${h.plural(sectors.length,'sector')}.${state.selected?` ${name(personBy.get(state.selected))} is selected.`:''}`);
  const q=new URLSearchParams({view:'atlas'});if(state.selected)q.set('person',state.selected);for(const key of ['colour','arrange','show'])if(state[key]!==MODES[key][0][0])q.set(key,state[key]);if(state.born!==null)q.set('born',String(state.born));
  research.sync(q);
  if(state.minimum!==null)q.set('bornFrom',state.minimum);
  for(const key of ['sex','surname','location'])if(state[key])q.set(key,state[key]);
  if(state.line){q.set('line',state.line);q.set('focus',state.focus);}
  if(state.region)q.set('geo',state.region);if(journeys&&!state.split)q.set('split','0');if(dna.size&&!state.markers)q.set('markers','off');
  try{history.replaceState(history.state,'','#'+q);}catch(_){/* a file:// page in some browsers */}}
 function refresh(){dominantCache.clear();positions();sync();schedule();}
 slider.addEventListener('input',()=>{const v=Number(slider.value);state.born=v>=hi?null:v;if(state.minimum!==null&&v<state.minimum)state.minimum=v===lo?null:v;stopPlay();refresh();});
 allYears.addEventListener('click',()=>{state.minimum=state.born=null;stopPlay();refresh();});
 function stopPlay(){if(playing){clearInterval(playing);playing=0;play.textContent='Play';play.setAttribute('aria-pressed','false');}}
 play.addEventListener('click',()=>{if(playing){stopPlay();return;}if(state.born===null||state.born>=hi)state.born=state.minimum??lo;play.textContent='Pause';play.setAttribute('aria-pressed','true');const by=Math.max(1,Math.round((hi-lo)/90));
  playing=setInterval(()=>{const next=(state.born??lo)+by;state.born=next>=hi?null:next;if(state.born===null)stopPlay();refresh();},90);refresh();});
 toolsButton.addEventListener('click',()=>{closeDirectory(false);research.closePanels();state.tools=!state.tools;sync();schedule();});
 // Search within the tree: matches stay bright on the drawing and the first eight are listed to choose from.
 const searchText=new Map(all.map(n=>{
  const events=h.pe(n.p);
  const path=dna.has(n.id)?placement(n.id).branchPath:'';
  const places=new Set([...events.map(e=>e.place_id),...(A.record_places?.[n.id]||[])]);
  return [n.id,h.fold([...(n.p.names||[]).map(x=>x.value),...h.personIdentifiers(n.p),...events.map(e=>h.eventDate(e,'')),n.year,n.country,path,
   ...[...places].map(id=>h.placeBy.get(id)?.name)].join(' '))];
 }));
 function find(){if(kind)closeDirectory(false);const query=h.fold(search.value).trim(),words=query.split(/\s+/).filter(Boolean);if(!words.length){matches=null;resultList.replaceChildren();resultStatus.textContent='';results.hidden=true;schedule();return;}
  // Enter selects the first result. An exact identifier must win even if more
  // than eight other people's identifiers start with the same characters.
  const found=all.filter(n=>words.every(w=>searchText.get(n.id).includes(w)));
  const exact=h.personId(search.value.trim());
  found.sort((a,b)=>(b.id===exact)-(a.id===exact)||name(a.p).localeCompare(name(b.p)));
  matches=new Set(found.map(n=>n.id));results.hidden=false;
  resultStatus.textContent=found.length?`${h.plural(found.length,'person')} match${found.length===1?'es':''}${found.length>8?'; the first 8 are listed':''}. Matches stay bright in the drawing.`:'No public person in the tree matches.';
  resultList.replaceChildren(...found.slice(0,8).map(n=>{
   const li=el('li'),b=button(name(n.p),'atlas-result'),span=h.lifespan(n.p);
   if(span)b.append(el('span',' '+span,'meta'));
   if(dna.has(n.id))b.append(el('span',' · '+dna.get(n.id).name,'meta'));
   b.addEventListener('click',()=>select(n.id,{centre:true,focus:true}));li.append(b);return li;
  }));
  schedule();
 }
 search.addEventListener('input',find);search.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();const first=resultList.querySelector('button');first?.click();}else if(e.key==='Escape'&&search.value){e.preventDefault();search.value='';find();}});
 results.hidden=true;

 // The directory uses the same filters and screen transform as the drawing.
 const shortcuts=el('div',undefined,'atlas-shortcuts');
 const directory=el('section',undefined,'atlas-directory');
 directory.hidden=true;directory.id='atlas-directory';directory.setAttribute('aria-label','Atlas directory');
 bar.after(shortcuts,directory);
 const directorySearch=el('input');directorySearch.type='search';directorySearch.placeholder='Person, family, place or ID';
 const directoryKicker=el('span','A readable route into the canopy','eyebrow');
 const directoryTitle=el('h2'),summary=el('p',undefined,'atlas-directory-summary'),list=el('ul',undefined,'atlas-directory-list');
 summary.setAttribute('role','status');list.setAttribute('role','list');
 const action=(text,run)=>{const b=button(text);b.onclick=run;return b;};
 const orders={
  families:[['early','Earliest roots'],['large','Largest families'],['name','Family name']],
  people:[['name','Name'],['early','Earliest year'],['id','Person ID']]
 };
 const sortBy=optionsMenu([]),sorting=field('Order by',sortBy);
 sorting.classList.add('atlas-sort');
 const familyOrder=el('div',undefined,'atlas-family-order');
 familyOrder.setAttribute('role','group');familyOrder.setAttribute('aria-label','Order families');
 for(const [value,label] of orders.families){
  const choose=action(label,()=>{sortBy.value=value;filterDirectory();});
  choose.dataset.order=value;familyOrder.append(choose);
 }
 const country=optionsMenu([['','All places'],...regions.map(r=>[r,r])]);
 const countryField=field('Birth or first known region',country);
 const savedOnly=el('input');savedOnly.type='checkbox';
 const savedField=field(h.portable?'Saved this visit':'Saved people only',savedOnly);
 savedField.className='atlas-directory-saved';
 const {savePerson,hasSavedPerson}=window.GenealogyReader;
 const saveRows=action('Download selection',()=>{
  const rows=selectedRows.map(({id,label,year,count,description})=>({id,label,year,count,description,profile:h.links[id],
   ...(kind==='dna'?placement(id):{})}));
  download('atlas-'+kind+'.json',JSON.stringify(rows,null,2));
 });
 const csvRows=action('Export these records',()=>{
  const rows=[['Person ID','Name','Birth','Death','Birth place','Death place','Parent IDs','Partner IDs',
    'Parent link assessments','Layout year','Year estimated','Region','Family anchor ID','Profile']];
  if(kind==='dna')rows[0].push('Branch','Published branch path','Placement note');
  for(const {id,label,year} of selectedRows){
   const n=nodes.get(id),events=h.pe(n.p);
   const record=k=>h.vitalRecord(n.p,k,events);
   const place=k=>h.eventPlace(record(k));
   const links=parents.get(id)||[];
   rows.push([id,label,h.eventDate(record('birth'),''),h.eventDate(record('death'),''),place('birth'),place('death'),
    links.map(x=>x.id).join('; '),(partners.get(id)||[]).map(x=>x.id).join('; '),
    links.map(x=>family(x.r)).join('; '),year,n.est?'Yes':'No',n.country,n.sector?.anchor,h.links[id]]);
   if(kind==='dna'){
    const {branch,branchPath,note}=placement(id);
    rows[rows.length-1].push(branch,branchPath,note);
   }
  }
  download('atlas-'+kind+'.csv',window.GenealogyAtlasResearch.csv(rows),'text/csv;charset=utf-8');
 });
 const back=action('Back to view',restore),familyFocus=el('span',undefined,'atlas-focus');
 const resetScope=action('Close family',()=>{remember();setLine('','');refresh();fit();});
 let opener,kind='',selectedRows=[],scope=new Set(),page=0,updateTimer=0;
 function updateDirectory(){
  if(kind!=='visible')return;
  clearTimeout(updateTimer);
  updateTimer=setTimeout(()=>{if(!dead&&kind==='visible')filterDirectory();},100);
 }
 const nav=pager('Atlas directory pages',n=>{page=n;drawDirectory();directoryTitle.focus();});
 const directorySwitch=action('Readable family list',()=>{
  if(kind==='families')returnToMap.click();else familyDirectory.click();
 });
 directorySwitch.setAttribute('aria-controls',directory.id);directorySwitch.setAttribute('aria-expanded','false');
 function directoryLabel(open){
  directorySwitch.textContent=open?'Show visual atlas':'Readable family list';
  directorySwitch.setAttribute('aria-expanded',String(open));
 }
 const closeDirectory=(focus=true)=>{
  directoryLabel(false);
  directory.hidden=true;list.replaceChildren();selectedRows=[];
  opener?.setAttribute('aria-expanded','false');if(focus)opener?.focus();kind='';
 };
 const returnToMap=action('Return to atlas',()=>{closeDirectory(false);canvas.focus();});
 const filters=el('div',undefined,'reader-filters');
 const searchField=field('Search this list',directorySearch);
 const familyTools=action('Sort & download',()=>{
  familyTools.setAttribute('aria-expanded',String(familyTools.getAttribute('aria-expanded')!=='true'));
 });
 familyTools.classList.add('atlas-family-tools');
 familyOrder.id=uid+'-family-order';saveRows.id=uid+'-download-selection';
 familyTools.setAttribute('aria-controls',familyOrder.id+' '+saveRows.id);
 directoryTitle.tabIndex=-1;
 directory.append(directoryKicker,directoryTitle,filters,summary,list,nav.element);
 const undo=[];
 function remember(){
  undo.push({selected:state.selected,region:state.region,show:state.show,born:state.born,
   marks:[...state.marks],hunt:state.hunt,matchMode:state.matchMode,since:state.since,
   minimum:state.minimum,sex:state.sex,surname:state.surname,location:state.location,
   line:state.line,focus:state.focus,cx:state.cx,cy:state.cy,k:state.k});
  if(undo.length>25)undo.shift();
 }
 function restore(){
  if(!undo.length)return;
  stopPlay();closeDirectory(false);Object.assign(state,undo.pop());locate();research.update();
  setLine(state.line,state.focus);
  if(menu)h.selectPerson(menu,state.selected||'');
  if(nodes.has(state.selected))fill(nodes.get(state.selected));
  else{panel.hidden=true;panel.replaceChildren();}
  refresh();changed();canvas.focus();
 }
 function setLine(mode,id){
  scope=new Set();
  const sector=nodes.get(id)?.sector;
  if(mode==='family'&&sector?.anchor){
   state.line=mode;state.focus=sector.anchor;
   scope=new Set(sector.members);
   return;
  }
  if(!nodes.has(id)||!['ancestors','descendants'].includes(mode)){state.line=state.focus='';return;}
  state.line=mode;state.focus=id;
  const graph=mode==='ancestors'?parents:children;
  const queue=[id];
  for(let i=0;i<queue.length;i++){
   const key=queue[i];if(scope.has(key))continue;
   scope.add(key);
   for(const link of graph.get(key)||[])if(nodes.has(link.id)&&!scope.has(link.id))queue.push(link.id);
  }
 }
 function focusFamily(sector,fromDirectory=false){
  if(!sector?.anchor)return;
  if(state.line!=='family'||state.focus!==sector.anchor||fromDirectory)remember();
  stopPlay();closeDirectory(false);
  if(fromDirectory)clearCriteria();
  setLine('family',sector.anchor);
  if(state.selected&&!scope.has(state.selected))clear();
  refresh();fit();canvas.focus();
  announce.textContent=sector.title+' · '+h.plural(shown.length,'person')+' shown.';
 }
 function focusLine(mode){
  if(!state.selected)return;
  remember();stopPlay();setLine(mode,state.selected);
  clearCriteria();refresh();fit();canvas.focus();
 }
 const wholeFamily=action('Show family',()=>focusFamily(nodes.get(state.selected)?.sector));
 const ancestors=action('Ancestors',()=>focusLine('ancestors'));
 const descendants=action('Descendants',()=>focusLine('descendants'));
 const scopeBar=el('div',undefined,'atlas-scope');
 scopeBar.append(familyFocus,wholeFamily,ancestors,descendants,resetScope);directory.after(scopeBar);
 setLine(hash.get('line')||hash.get('lens')||state.line,h.personId(hash.get('focus')||hash.get('person'))||state.focus);
 function syncScope(){
  scopeBar.hidden=!state.selected&&!state.focus;
  resetScope.hidden=!state.focus;
  wholeFamily.hidden=!nodes.get(state.selected)?.sector?.anchor||state.line==='family';
  ancestors.hidden=descendants.hidden=!state.selected;
  back.hidden=!undo.length;
  for(const [input,key,graph] of [[ancestors,'ancestors',parents],[descendants,'descendants',children]]){
   input.disabled=!graph.get(state.selected)?.length;
   input.setAttribute('aria-pressed',String(state.line===key&&state.selected===state.focus));
  }
  familyFocus.textContent=state.line==='family'?nodes.get(state.focus).sector.title:state.focus?(state.line==='ancestors'?'Ancestors':'Descendants')+' of '+name(nodes.get(state.focus).p):
   state.selected?name(nodes.get(state.selected).p):'';
 }
 const earliest=years.length ? Math.min(...years) : 0;
 const cutoff=earliest<1700&&hi>1700?1699:Math.min(hi-1,earliest+49);
 if(hash.get('era')==='early'&&years.length)state.born=cutoff;
 const fold=value=>h.fold(String(value||''));
 const byYear=(a,b)=>(a.year??Infinity)-(b.year??Infinity)||a.label.localeCompare(b.label);
 let rootRows;
 function familyRows(){return rootRows??=sectors.filter(s=>s.anchor).map(s=>{
  const candidates=s.members.map(id=>nodes.get(id));
  const dated=candidates.filter(n=>!n.est&&Number.isFinite(n.year));
  const year=dated.length?Math.min(...dated.map(n=>n.year)):null;
  const links=s.members.flatMap(id=>parents.get(id)||[]);
  const description=!links.length?'No parent links recorded.':links.some(x=>!h.firm(x.r))?
   'Parentage includes unresolved or unassessed links.':'Parent links are documented or probable.';
  return {id:s.anchor,label:s.title,year,count:s.members.length,description,
   search:fold([s.title,...candidates.map(n=>searchText.get(n.id))].join(' '))};
 });}
 function peopleRows(){
  view();
  const candidates=kind==='people'?all:kind==='early'?all.filter(n=>n.year!==null&&n.year<=cutoff):
   kind==='dna'?all.filter(n=>dna.has(n.id)):
   shown.filter(n=>{
    const x=n.x*scale+tx,y=n.y*scale+ty;
    return x>=0&&x<=width&&y>=0&&y<=height;
   });
  return candidates.map(n=>{
   const branch=dna.get(n.id);
   const detail=kind==='dna'?placement(n.id):null;
   const description=[n.est?'Estimated year':'',n.country,n.sector?.title,detail?.branchPath||branch?.name,n.id].filter(Boolean).join(' · ');
   return {id:n.id,label:name(n.p),year:n.year,description,search:fold([searchText.get(n.id),description,detail?.note].join(' '))};
  });
 }
 function familyResults(words){
  const roots=familyRows();
  if(!words.length&&roots.length)return roots;
  // A name or former ID opens that person's own household, including an isolated profile.
  const people=all.filter(n=>words.every(w=>searchText.get(n.id).includes(w)));
  if(!people.length)return roots.filter(row=>words.every(w=>row.search.includes(w)));
  return people.map(n=>({id:n.id,label:name(n.p),year:n.est?null:n.year,count:n.sector?.anchor?n.sector.size:1,
   description:h.lifespan(n.p)||'Dates not recorded',person:true}));
 }
 function familyCard(row,index){
  const {id,label,year,count,description,person}=row,sector=nodes.get(id).sector;
  const path=!h.portable&&sector?.anchor&&A.family_pages?.[sector.anchor];
  const li=el('li',undefined,'atlas-family-entry'),title=el('h4');
  function visit(pid,text){
   if(!h.portable&&h.links[pid])return anchor(h.links[pid],text);
   const pick=action(text,()=>select(pid,{centre:true,focus:true}));
   pick.classList.add('atlas-person-link');return pick;
  }
  const subtitle=person?'Public profile':(year?year+' onwards':'Recorded family context')+' · '+h.plural(count,'person');
  title.append(!person&&path?anchor(h.prefix+path,label):visit(id,person&&year?label+' · '+year:label));
  li.append(el('span',subtitle,'eyebrow'),title,el('p',description,'meta'));
  const controls=el('div',undefined,'atlas-family-actions'),detail=el('div',undefined,'atlas-household');
  detail.hidden=true;detail.id=uid+'-household-'+index;
  const read=action('Read the household',()=>{
   if(!detail.hasChildNodes()){
    detail.append(household(h,id,{parents,children,partners},visit));
    if(!h.portable){
     const links=el('div',undefined,'reader-links');
     if(h.links[id])links.append(anchor(h.links[id],'Read the dossier →'));
     if(person&&path)links.append(anchor(h.prefix+path,'Full family group →'));
     links.append(anchor(h.prefix+'connections.html?a='+encodeURIComponent(id),'Trace a connection →'));
     detail.append(links);
    }
   }
   detail.hidden=!detail.hidden;
   read.setAttribute('aria-expanded',String(!detail.hidden));
  });
  read.setAttribute('aria-controls',detail.id);read.setAttribute('aria-expanded','false');
  const locate=action('Locate on canvas',()=>{
   if(person){select(id,{centre:true});focusLine('descendants');}
   else focusFamily(sector,true);
  });
  locate.classList.add('atlas-directory-focus');
  controls.append(read,locate);li.append(controls,detail);
  return li;
 }
 function drawDirectory(){
  const limit=kind==='families'?20:12,start=page*limit;
  list.replaceChildren(...selectedRows.slice(start,start+limit).map((row,index)=>{
   if(kind==='families')return familyCard(row,index);
   const li=el('li');
   const open=action(row.label,()=>{
    closeDirectory(false);select(row.id,{centre:true,focus:true});changed();
   });
   li.append(open,el('p',[row.year,row.description].filter(Boolean).join(' · '),'meta'));
   if(kind==='dna'){
    const branch=dna.get(row.id),note=placementNotes.get(row.id);
    if(note)li.append(el('p',note));
    li.append(anchor(h.prefix+branch.url,'Open '+branch.name),' · ');
   }
   const url=h.links[row.id];
   if(url)li.append(anchor(url,'Profile'));
   if(url&&savePerson)li.append(savePerson(row.id));
   return li;
  }));
  nav.update(page,Math.ceil(selectedRows.length/limit));
 }
 function filterDirectory(){
  const words=fold(directorySearch.value).trim().split(/\s+/).filter(Boolean);
  const families=kind==='families',records=families?familyResults(words):peopleRows();
  selectedRows=families?records.slice():records.filter(r=>(!country.value||nodes.get(r.id).country===country.value)&&
    (!savedOnly.checked||hasSavedPerson(r.id))&&words.every(w=>r.search.includes(w)));
  selectedRows.sort(sortBy.value==='early'?byYear:sortBy.value==='large'?(a,b)=>b.count-a.count||byYear(a,b):
    sortBy.value==='id'?(a,b)=>a.id.localeCompare(b.id,undefined,{numeric:true}):(a,b)=>a.label.localeCompare(b.label)||byYear(a,b));
  for(const b of familyOrder.children)b.setAttribute('aria-pressed',String(sortBy.value===b.dataset.order));
  const total=selectedRows.length.toLocaleString();
  if(families){
   summary.textContent=!selectedRows.length?'No matching public profiles.':selectedRows[0].person?
    h.plural(selectedRows.length,'matching public profile')+'.':
    h.plural(selectedRows.length,'connected family starting point')+'. Search also reaches individual profiles, including singletons.';
  }else summary.textContent=total+' of '+records.length.toLocaleString()+(kind==='visible'?' people in this frame':' people');
  csvRows.disabled=saveRows.disabled=!selectedRows.length;page=0;drawDirectory();
 }
 directorySearch.oninput=sortBy.onchange=country.onchange=savedOnly.onchange=filterDirectory;
 function savedChanged(){
  if(!kind||!savedOnly.checked)return;
  const focused=list.contains(document.activeElement);
  filterDirectory();
  if(focused)directorySearch.focus();
 }
 window.addEventListener('genealogy:notebookchange',savedChanged);
 directory.onkeydown=e=>{if(e.key==='Escape'){e.preventDefault();closeDirectory();}};
 let automatic=false;
 function directoryButton(text,key,heading){
  const b=action(text,()=>{
   if(kind===key&&!directory.hidden){closeDirectory();return;}
   stopPlay();closeDirectory(false);research.closePanels();
   opener=b;kind=key;directoryTitle.textContent=heading;directorySearch.value='';
   const families=kind==='families';
   directoryLabel(families);
   directoryKicker.hidden=!families;
   if(families){
    familyTools.setAttribute('aria-expanded','false');
    filters.replaceChildren(returnToMap,familyTools,familyOrder,sorting,saveRows,searchField);
   }else filters.replaceChildren(searchField,sorting,countryField,savedField,saveRows,csvRows,returnToMap);
   searchField.firstChild.textContent=families?'Find a family or person':'Search this list';
   returnToMap.textContent=families?'Return to the canvas':'Return to atlas';
   directory.classList.toggle('family-index',families);
   directorySearch.placeholder=families?'Name, place or ID…':kind==='dna'?'Person, branch, placement note or ID':'Person, family, place or ID';
   if(state.tools){state.tools=false;sync();}
   sortBy.replaceChildren(...orders[families?'families':'people'].map(([value,label])=>new Option(label,value)));
   if(kind==='early')sortBy.value='early';
   csvRows.hidden=countryField.hidden=families;savedField.hidden=families||!hasSavedPerson;
   country.value='';savedOnly.checked=false;directory.hidden=false;
   b.setAttribute('aria-expanded','true');filterDirectory();
   if(!automatic)directorySearch.focus();
  });
  b.setAttribute('aria-controls',directory.id);b.setAttribute('aria-expanded','false');
  shortcuts.append(b);
  return b;
 }
 const peopleDirectory=directoryButton('People directory','people','All people in the atlas');
 const familyDirectory=directoryButton('Family directory','families','Families and their starting points');
 directoryButton('Visible records','visible','People in the current frame');
 let listEarly,focusEarly;
 if(years.length){
  listEarly=directoryButton('Early roots','early','People through '+cutoff);
  focusEarly=action('Focus through '+cutoff,()=>{
   remember();stopPlay();closeDirectory(false);
   if(h.portable&&state.born===cutoff)state.minimum=state.born=null;
   else{setLine('','');clearCriteria();state.born=cutoff;}
   state.tools=!h.portable;refresh();fit();canvas.focus();
  });
  if(h.portable){
   listEarly.textContent='List early profiles';
   const earlyActions=el('div',undefined,'atlas-early');
   earlyActions.append(focusEarly,listEarly);intro.append(earlyActions);
  }else shortcuts.append(focusEarly);
 }
 const dnaDirectory=dna.size&&directoryButton('DNA placements','dna','Documentary placements on the atlas');
 let syncPlacements,toggleList;
 if(h.portable&&dnaDirectory){
  // The portable file has no server. Use only the placements already published in it.
  const placed=[...dna.keys()].map(id=>nodes.get(id)).filter(Boolean);
  const side=el('aside',undefined,'atlas-placements'),heading=el('h3','Y-DNA placements');
  side.id='atlas-placements';heading.id=side.id+'-heading';side.setAttribute('aria-labelledby',heading.id);
  toggleList=action(`Y-DNA list · ${placed.length}`,()=>{
   if(!panel.hidden){clear();state.hidePlacements=false;}
   else state.hidePlacements=!state.hidePlacements;
   syncPlacements();
  });
  toggleList.className='portable-placements';toggleList.setAttribute('aria-controls',side.id);
  const close=action('×',()=>{toggleList.click();toggleList.focus();});
  close.className='atlas-close';close.setAttribute('aria-label','Hide Y-DNA placements');
  const head=el('div',undefined,'atlas-panel-head');head.append(heading,close);
  const query=el('input'),label=el('label','Person, branch or ID');
  query.id=side.id+'-query';query.type='search';label.htmlFor=query.id;
  const total=el('p',undefined,'hint'),list=el('ol');
  total.setAttribute('role','status');
  const browse=action('Browse all placements',()=>dnaDirectory.click());
  side.append(head,label,query,browse,total,list);layout.append(side);
  let previous=[];
  syncPlacements=()=>{
   side.hidden=!!state.hidePlacements||!panel.hidden;
   toggleList.setAttribute('aria-expanded',String(!side.hidden));
   if(side.hidden)return;
   const words=h.fold(query.value).split(/\s+/).filter(Boolean);
   const rows=placed.filter(n=>on.has(n.id)&&words.every(t=>searchText.get(n.id).includes(t)||h.fold(placementNotes.get(n.id)||'').includes(t)));
   total.textContent=`${rows.length} of ${placed.length} placements`+(rows.length>50?' · first 50 shown':'');
   const visible=rows.slice(0,50);
   if(previous.length===visible.length&&visible.every((n,i)=>n===previous[i]))return;
   previous=visible;
   list.replaceChildren(...visible.map(n=>{
    const {branch,branchPath,note}=placement(n.id);
    const item=el('li'),person=action(name(n.p),()=>select(n.id,{centre:true,focus:true}));
    const tag=el('span',branch);tag.title=branchPath;
    person.append(el('small',[n.p.external_id||n.id,n.year].filter(Boolean).join(' · ')),tag);
    if(note)person.append(el('small',note));
    item.append(person);return item;
   }));
  };
  query.oninput=syncPlacements;
 }
 const research=window.GenealogyAtlasResearch.controls({
  all,parents,children,partners,dna,h,hash,state,shortcuts,action,refresh,closeDirectory,
  focus:()=>canvas.focus(),show:()=>shown,
  resetScope:()=>{remember();stopPlay();clearCriteria();setLine('','');fit();},
  selectPerson:id=>select(id,{centre:true,focus:true})
 });
 const fullscreen=action('Full screen',async()=>{
  try{
   if(document.fullscreenElement===section)await document.exitFullscreen();
   else await section.requestFullscreen();
  }catch(_){announce.textContent='Full screen is unavailable in this browser.';}
 });
 if(section.requestFullscreen&&document.fullscreenEnabled!==false){
  const fullLabel=()=>{
   const label=document.fullscreenElement===section?'Exit full screen':'Full screen';
   fullscreen.textContent=h.portable?'⛶':label;
   fullscreen.title=label;fullscreen.setAttribute('aria-label',label);
  };
  fullLabel();shortcuts.append(fullscreen);
  section.onfullscreenchange=()=>{fullLabel();changed();};
 }
 const helpButton=action('How to explore',()=>{help.tabIndex=-1;help.focus();help.scrollIntoView({block:'center'});});
 shortcuts.append(back,helpButton);

 // Keep the primary views beside the search field and give the canvas
 // the remaining viewport. The other views still work with one click
 // below the drawing, or the menu brings them up to the toolbar.
 const toolbar=output.parentElement.querySelector(':scope > .tree-toolbar');
 const modes=toolbar?.querySelector('.tree-modes');
 const originalModes=Array.from(modes?.children||[]);
 const extra=el('div',undefined,'atlas-extra'),optionsBar=el('div',undefined,'atlas-other-views');
 extra.id='atlas-extra';
 const more=action('☰',()=>{
  const here=more.getAttribute('aria-pressed')!=='true';
  more.setAttribute('aria-pressed',String(here));
  if(here){bar.after(extra);extra.querySelector('button')?.focus();}
  else section.append(extra);
 });
 more.setAttribute('aria-label','More tree views and tools');
 more.setAttribute('aria-pressed','false');more.setAttribute('aria-controls',extra.id);
 extra.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&more.getAttribute('aria-pressed')==='true'){
   e.preventDefault();more.click();more.focus();
  }
 });
 if(modes){
  const primary=h.portable?['atlas','branches','dna']:['atlas','branches','timeline','dna'];
  for(const b of originalModes)if(!primary.includes(b.dataset.treeView))optionsBar.append(b);
  toolsButton.before(toolbar,more,directorySwitch);
  toolsButton.className='atlas-tools-toggle';
  more.className='atlas-more';directorySwitch.className='atlas-switch';
  optionsBar.setAttribute('role','group');optionsBar.setAttribute('aria-label','Additional tree views');
  extra.append(optionsBar,shortcuts,actions);section.append(extra);
  if(h.portable){
   toolsButton.setAttribute('aria-label','Filters & tools');
   shortcuts.prepend(directorySwitch);
   if(pins){
    pins.className='portable-pins';pins.textContent='◇';
    pins.append(el('span',' Pins'));pins.setAttribute('aria-label','Y-DNA pins');
    pins.title='Y-DNA pins';more.before(pins,toggleList);
   }
   if(fullscreen.parentNode){
    fullscreen.className='portable-fullscreen';
    more.before(fullscreen);
   }
  }else extra.append(readable);
  stage.append(intro);
  section.classList.add('atlas-workspace');
 }
 const placeOptions=new Map(),placesBar=el('div',undefined,'atlas-regions');
 const portal=h.portable&&document.querySelector('.portable-search');
 if(portal){
  const guide=el('div',undefined,'atlas-guide');
  const key=el('details'),method=el('details');
  key.append(el('summary','Colour key'),swatches);
  method.append(el('summary','Data & method'),
   el('p','The atlas uses the public people, records and relationships in this edition. Each sector groups relatives. In the year view the earliest dates sit near the centre.'),
   el('p','We use birth, baptism or christening dates first. For an undated birth, the layout counts back from the first dated record, allowing 60 years for death or burial, 25 for marriage and 30 for other events. If no record is dated, we use relatives, allowing 28 years per generation.'),
   el('p','Hollow dots mark estimates and missing dates. The estimates position people on the drawing. They do not change the recorded dates.'));
  if(dna.size)method.append(el('p','Diamonds mark published Y-DNA placements. A placement may follow a documented family line and does not imply that the person took a test.'));
  guide.append(key,method);lines.after(guide);
  portal.append(searchWrap);
  peopleDirectory.setAttribute('aria-label','People directory');
  peopleDirectory.title='People directory';peopleDirectory.textContent='▦';
  portal.after(peopleDirectory);
  placesBar.setAttribute('role','group');placesBar.setAttribute('aria-label','Filter atlas by place');
  const totals=new Map();
  for(const n of all)totals.set(n.country,(totals.get(n.country)||0)+1);
  for(const key of ['',...regions.slice().sort((a,b)=>totals.get(b)-totals.get(a))]){
   const b=action(key||'All places',()=>{
    closeDirectory(false);region.value=key;region.onchange();
   });
   if(key){
    b.style.setProperty('--place-colour',categories.country.colour(key));
    b.append(el('small',totals.get(key).toLocaleString()));
   }
   placesBar.append(b);placeOptions.set(key,b);
  }
  section.before(placesBar);
 }
 function markFamily(){
  if(portal)for(const b of document.querySelectorAll('[data-atlas-family]'))
   b.setAttribute('aria-pressed',String(state.line==='family'&&state.focus===b.dataset.atlasFamily));
 }
 function showBranch(id){focusFamily(sectors.find(s=>s.anchor===id),true);}
 function releaseToolbar(){
  if(modes){modes.append(...originalModes);output.before(toolbar);}
  if(portal){searchWrap.remove();peopleDirectory.remove();placesBar.remove();}
 }

 // The first drawing: the person in the box or the address is selected and brought into view.
 positions();const asked=menu?.value&&nodes.has(menu.value)?menu.value:null;
 if(asked&&asked!==state.selected)select(asked,{centre:visible(nodes.get(asked))});else if(asked)fill(nodes.get(asked));else{state.selected=null;}
 sync();changed();
 if(!h.portable&&!asked&&!hash.size&&!location.search&&window.matchMedia?.('(max-width: 700px)').matches){
  automatic=true;familyDirectory.click();automatic=false;
 }
 return {zoom:f=>zoom(f),fit,family:showBranch,markFamily,dispose(){dead=true;releaseToolbar();if(hoverFrame)cancelAnimationFrame(hoverFrame);window.removeEventListener('genealogy:notebookchange',savedChanged);stopPlay();clearTimeout(updateTimer);if(frame)cancelAnimationFrame(frame);observer?.disconnect();}};
};
// Redrawing the tree keeps session choices. Following a new bookmark instead
// runs the same parser as the first visit, including legacy filters and scopes.
window.GenealogyAtlas.resetAddress=()=>{savedState=null;};
})();

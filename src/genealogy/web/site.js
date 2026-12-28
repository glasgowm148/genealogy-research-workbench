/* Offline progressive enhancements. All record values enter the DOM as text. */
(() => {
'use strict';
const scriptSource = document.currentScript?.src || location.href;
// Early catalogue shortcuts pointed to the root of the site. Honour them
// there as well as at the catalogue, preserving any combined filters.
if (location.search && document.querySelector('.home-hero')) {
 const query=new URLSearchParams(location.search);
 if(['region','missingFather','original'].some(key=>query.has(key))){
  location.replace('catalogue.html'+location.search+location.hash);
  return;
 }
}
const raw = document.getElementById('site-data');
let page = {}; try { page = raw ? JSON.parse(raw.textContent) : {}; } catch (_) { page = {}; }
// Interactive pages load one shared data script; older builds embedded it here.
let data = window.GENEALOGY_SITE_DATA || page;
if (!data || typeof data !== 'object') data = {};
const root = page.site?.root ?? '';
const list = key => Array.isArray(data[key]) ? data[key] : Object.values(data[key] || {});
const people=list('people'), events=list('events'), places=list('places'), relationships=list('relationships'), claims=list('claims');
const personBy=new Map(people.map(p=>[p.id,p])), eventBy=new Map(events.map(e=>[e.id,e])), placeBy=new Map(places.map(p=>[p.id,p]));
// A place's region as the project files it, else the last part of its name as written; site.py's place_region_of agrees.
const regionOfPlace=(p,unplaced='')=>{if(p.region)return String(p.region).trim();const parts=String(p.name).split(',').map(s=>s.trim()).filter(Boolean);return parts.length>1?parts[parts.length-1]:unplaced||parts[0]||'';};
// Only citations that state their quality or information are shipped.
const citationBy=new Map(list('citations').map(c=>[c.id,c]));
const portable=document.body.hasAttribute('data-portable');
const links=Object.fromEntries(Object.entries(data.site?.people_urls||{}).map(([id,url])=>
 [id,portable?'#view=family&person='+encodeURIComponent(id):window.GENEALOGY_SITE_DATA?root+url:url]));
const $=(s,r=document)=>r.querySelector(s);
const $$=(s,r=document)=>[...r.querySelectorAll(s)];
const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);if(cls)n.className=cls;return n;};
const svgEl=(tag,attrs={})=>{const n=document.createElementNS('http://www.w3.org/2000/svg',tag);Object.entries(attrs).forEach(([k,v])=>n.setAttribute(k,String(v)));return n;};
const name=p=>p?.display_name||p?.names?.[0]?.value||p?.id||'Unknown person';
const norm=v=>String(v??'').normalize('NFKD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
// [names.variants]: every listed spelling (casefolded) and its canonical surname.
const VARIANTS=new Map(Object.entries(data.site?.name_variants||{}));
const canonical=s=>VARIANTS.get(String(s||'').toLowerCase())||s||'';
// Search text and queries rewrite each listed spelling to the canonical one, so any spelling finds them all.
const FOLD=new Map([...VARIANTS].map(([k,v])=>[norm(k),norm(v)]).filter(([k,v])=>k&&k!==v));
const escapeRe=k=>k.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
const FOLD_RE=FOLD.size?new RegExp('(?<![\\p{L}\\p{N}])(?:'+[...FOLD.keys()].sort((a,b)=>b.length-a.length).map(escapeRe).join('|')+')(?![\\p{L}\\p{N}])','gu'):null;
const fold=v=>FOLD_RE?norm(v).replace(FOLD_RE,t=>FOLD.get(t)):norm(v);
const eventsByPerson=new Map,relationsByPerson=new Map,claimsByPerson=new Map;
const personalEvent=(e,id)=>e.non_principal_ids?.includes(id)
 ? {...e,kind:'mention in '+e.kind.replaceAll('_',' ')+' record'}:e;
window.GenealogyReader.personalEvent=personalEvent;
for(const e of events)for(const id of e.participant_ids||[]){if(!eventsByPerson.has(id))eventsByPerson.set(id,new Map);eventsByPerson.get(id).set(e.id,personalEvent(e,id));}
for(const p of people)for(const id of p.event_ids||[]){if(!eventsByPerson.has(p.id))eventsByPerson.set(p.id,new Map);if(eventBy.has(id))eventsByPerson.get(p.id).set(id,personalEvent(eventBy.get(id),p.id));}
for(const r of relationships)for(const id of new Set([r.subject_id,r.object_id])){if(!relationsByPerson.has(id))relationsByPerson.set(id,[]);relationsByPerson.get(id).push(r);}
for(const c of claims){if(!claimsByPerson.has(c.subject_id))claimsByPerson.set(c.subject_id,[]);claimsByPerson.get(c.subject_id).push(c);}
const CONFIDENCE={documented:'Documented',probable:'Probable',possible:'Possible',disproved:'Disproved'};
const BROAD=new Set(['parish','district','county','region','country','approximate']);
const GRADES=data.site?.grades||{};
const relLabel=r=>[(GRADES[r?.grade]||CONFIDENCE[r?.confidence]||'Unassessed tree link')+(Number.isInteger(r?.estimate)?` (${r.estimate}%)`:''),r?.tree_status?`tree-marked ${r.tree_status}`:''].filter(Boolean).join(' · ');
// One badge system, as site.py draws it: family (colour and glyph) from the guide entry each pill links to.
const FAMILY={documented:'documented',probable:'probable',possible:'possible',disproved:'conflict',unknown:'unassessed',supported:'documented',asserted:'unassessed',disputed:'conflict',rejected:'conflict'};
const GLYPH={documented:'✓',probable:'~',possible:'?',unassessed:'○',conflict:'✕',tree:'◇'};
const GUIDE_STATUS=new Set(['asserted','supported','disputed','rejected','open','draft','reviewed','final','resolved','closed']);
const badgeEl=(words,anchor,family)=>{const a=el('a',undefined,`badge evidence-badge badge-${family}`);a.href=`${root}evidence.html#${anchor}`;if(GLYPH[family]){const g=el('span',GLYPH[family],'badge-glyph');g.setAttribute('aria-hidden','true');a.append(g);}a.append(words);return a;};
const relBadges=r=>{const c=String(r?.confidence||'unknown'),graded=GRADES[r?.grade],out=[badgeEl((graded||CONFIDENCE[c]||'Unassessed tree link')+(Number.isInteger(r?.estimate)?` (${r.estimate}%)`:''),graded?`grade-${r.grade}`:c==='unknown'?'confidence-tree-link':`confidence-${c}`,FAMILY[graded?data.site?.grade_confidence?.[r.grade]:c]||'unassessed')];if(r?.tree_status)out.push(' ',badgeEl(`Tree-marked ${r.tree_status}`,'tree-marked','tree'));return out;};
const statusBadge=(status,words)=>{const key=String(status||'draft').toLowerCase(),b=badgeEl(words,GUIDE_STATUS.has(key)?`status-${key}`:'research-status',GUIDE_STATUS.has(key)&&FAMILY[key]||'status');b.dataset.status=status||'';return b;};
// Recorded sibling links are drawn beside their sibling in the family view.
const {SIBLING_KINDS,PARENT_KINDS,PARTNER_KINDS}=window.GenealogyReader;
const relKind=r=>r?.pedigree&&r.pedigree!=='birth'?`${r.kind} (${r.pedigree})`:(r?.kind||'relationship');
const pe=p=>[...(eventsByPerson.get(p.id)?.values()||[])];
const year=v=>{const m=String(v||'').match(/\b(\d{3,4})\b/);return m?Number(m[1]):null;};
// A person's events in date order, their surname and recorded lifespan, as the catalogue rows show them.
const vitalYear=v=>/^\s*(?:(?:aft(?:er)?|bef(?:ore)?)(?:\b|(?=\d))|[<>])/i.test(v||'')?null:year(v);
const byDate=(a,b)=>(year(a.date)??Infinity)-(year(b.date)??Infinity)||String(a.date||'').localeCompare(String(b.date||''))||a.id.localeCompare(b.id);
const surnameOf=p=>(p?.names||[]).find(n=>n.surname)?.surname||'';
const QUALIFIER={BEF:'bef. ',BEFORE:'bef. ',AFT:'aft. ',AFTER:'aft. '};
// A published assessment may select a later record. Keep every alternative
// in the chronological list, but use one account in summaries and exports.
const vitalRecord=(p,kind,records=pe(p))=>{
 const selected=p.vital_events?.[kind],short=kind==='birth'?'birt':'deat';
 return records.find(e=>(!selected||e.id===selected)&&[kind,short].includes(String(e.kind).toLowerCase()));
};
// Use this subset for derived years, colours and ordering only. Timelines
// and event lists must continue to include the competing records.
const preferredEvents=(p,records=pe(p))=>{
 const choices=p.vital_events;
 if(!choices)return records;
 return records.filter(event=>{
  const kind=String(event.kind).toLowerCase();
  const chosen=kind==='birth'||kind==='birt'?choices.birth:kind==='death'||kind==='deat'?choices.death:null;
  return !chosen||event.id===chosen;
 });
};
const lifespan=p=>{const ev=pe(p);return [['birth','b.'],['death','d.']].map(([kind,label])=>{const e=vitalRecord(p,kind,ev);const y=e&&year(e.date);if(!y)return '';const q=/^\s*(ABOUT|ABT|EST|CAL|CIRCA|CA|C|BEF|BEFORE|AFT|AFTER|BET|FROM|INT)\b/i.exec(e.date);return `${label} ${q?(QUALIFIER[q[1].toUpperCase()]||'c. '):''}${y}`;}).filter(Boolean).join(' – ');};
const linkTo=(id,label)=>{if(!links[id])return document.createTextNode(label);const a=el('a',label);a.href=links[id];return a;};
const eventPlace=e=>placeBy.get(e?.place_id)?.name||e?.place_wording||'';
const vitalDates=p=>{const e=pe(p);return ['birth','death'].map(k=>vitalRecord(p,k,e));};
const dates=p=>vitalDates(p).map(x=>x?.date||'Unknown');
// Readable dates, worded as dates.display_date words them in the pages: "24 May 1731",
// "1754" for a year-precision date, "c. 1754", "before 1800"; free text as recorded.
const MON=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'],MON3=MON.map(m=>m.toUpperCase());
const MONTH_WORDS={JANUARY:'JAN',FEBRUARY:'FEB',MARCH:'MAR',APRIL:'APR',JUNE:'JUN',JULY:'JUL',AUGUST:'AUG',SEPT:'SEP',SEPTEMBER:'SEP',OCTOBER:'OCT',NOVEMBER:'NOV',DECEMBER:'DEC'};
const QWORD={ABOUT:'c.',ABT:'c.',CIRCA:'c.',CA:'c.',C:'c.',EST:'c.',ESTIMATED:'c.',CAL:'c.',CALCULATED:'c.',BEF:'before',BEFORE:'before',AFT:'after',AFTER:'after',FROM:'from',TO:'to',INT:''};
const QNOTE={EST:'estimated',ESTIMATED:'estimated',CAL:'calculated',CALCULATED:'calculated'},APPROX=['approximate','about','circa','estimated'];
const monthDays=(y,m)=>m?new Date(Date.UTC(y,m,0)).getUTCDate():31;
const dateParts=t=>{t=t.trim();let m=/^([1-9]\d{2,3})(?:-(\d{2})(?:-(\d{2}))?)?$/.exec(t);
 if(m){const y=+m[1],mo=+(m[2]||0),d=mo?+(m[3]||0):0;return mo<=12&&d<=monthDays(y,mo)?[y,mo,d,'']:null;}
 t=t.replace(/\b(\d{1,2})(?:ST|ND|RD|TH)\b/g,'$1');for(const [w,s] of Object.entries(MONTH_WORDS))t=t.replace(new RegExp(`\\b${w}\\b`,'g'),s);
 const Y='([1-9]\\d{2,3})(/\\d{1,4})?';
 m=new RegExp(`^(?:(\\d{1,2})\\s+)?([A-Z]{3})\\s+${Y}$`).exec(t);if(m&&MON3.includes(m[2])&&+(m[1]||0)<=monthDays(+m[3],MON3.indexOf(m[2])+1))return [+m[3],MON3.indexOf(m[2])+1,+(m[1]||0),m[4]||''];
 m=new RegExp(`^([A-Z]{3})\\s+(\\d{1,2})\\s+${Y}$`).exec(t);if(m&&MON3.includes(m[1])&&+m[2]<=monthDays(+m[3],MON3.indexOf(m[1])+1))return [+m[3],MON3.indexOf(m[1])+1,+m[2],m[4]||''];
 m=new RegExp(`^${Y}$`).exec(t);return m?[+m[1],0,0,m[2]||'']:null;};
const dateWords=([y,mo,d,dual],pr)=>{if(pr==='decade')return `${Math.floor(y/10)*10}s`;if(pr==='year')mo=0;if(pr==='year'||pr==='month')d=0;return [d&&mo?String(d):'',mo?MON[mo-1]:'',`${y}${dual}`].filter(Boolean).join(' ');};
const showDate=(value,precision)=>{const original=String(value??'').trim().split(/\s+/).join(' ');if(!original)return '';const pr=String(precision||'').trim().toLowerCase(),notes=[];let t=original.toUpperCase().replace(/,/g,' ');
 const cal=/^@#D([A-Z ]+?)\s*@\s*/.exec(t);if(cal){t=t.slice(cal[0].length);if(cal[1].trim()!=='GREGORIAN')notes.push(cal[1].trim().toLowerCase().replace(/\b\w/g,c=>c.toUpperCase()));}
 const phrase=/\s*\((.*)\)\s*$/.exec(original);if(phrase){t=t.slice(0,t.lastIndexOf('('));notes.push(phrase[1].trim());}
 t=t.split(/\s+/).filter(Boolean).join(' ');let approx=APPROX.includes(pr),words;if(pr==='estimated')notes.push('estimated');
 const b=/^(?:BET|BETWEEN)\s+(.+?)\s+AND\s+(.+)$/.exec(t)||/^FROM\s+(.+?)\s+TO\s+(.+)$/.exec(t);
 if(b){const ends=[dateParts(b[1]),dateParts(b[2])];if(!ends[0]||!ends[1])return original;const bet=t.startsWith('BET');words=`${bet?'between':'from'} ${dateWords(ends[0],pr)} ${bet?'and':'to'} ${dateWords(ends[1],pr)}`;}
 else{const q=/^(ABOUT|ABT|CIRCA|CA|C|ESTIMATED|EST|CALCULATED|CAL|BEFORE|BEF|AFTER|AFT|FROM|TO|INT)(?:\.\s*|\s+|(?=\d))/.exec(t);const parts=dateParts(q?t.slice(q[0].length):t);if(!parts)return original;words=dateWords(parts,pr);
  if(q){if(QWORD[q[1]])words=`${QWORD[q[1]]} ${words}`;if(QNOTE[q[1]])notes.unshift(QNOTE[q[1]]);approx=false;}if(approx)words=`c. ${words}`;}
 for(const n of new Set(notes))words+=` (${n})`;return words;};
const eventDate=(e,missing='Date unknown')=>showDate(e?.date,e?.date_precision)||missing;
const {peek}=window.GenealogyReader;
window.GenealogyReader.eventDate=eventDate;
// Birth and death as a reader writes them; dates() keeps the recorded values for sorting.
const shownDates=p=>vitalDates(p).map(x=>eventDate(x,'Unknown'));
// One rule for every printed count: "1 study", "2 studies", "1 person".
const PLURALS={person:'people',study:'studies',family:'families',search:'searches',match:'matches',child:'children'};
const plural=(n,word)=>`${Number(n).toLocaleString()} ${n===1?word:PLURALS[word]||word+'s'}`;
// A family link read the right way round from one side: "is the daughter of", "is the spouse of".
const ROLE={child:{M:'son',F:'daughter'},parent:{M:'father',F:'mother'}},PED={adopted:'adopted ',adoptive:'adoptive ',foster:'foster ',step:'step-'};
const relPhrase=(r,id)=>{const k=String(r?.kind||'').toLowerCase(),sex=String(personBy.get(id)?.sex||'').toUpperCase();
 if(PARENT_KINDS.includes(k)){const side=r.subject_id===id?'child':'parent',ped=r.pedigree&&r.pedigree!=='birth'?(side==='parent'&&r.pedigree==='adopted'?'adoptive ':PED[r.pedigree]||`${r.pedigree} `):'';
  const role=side==='parent'&&(k==='father'||k==='mother')?k:ROLE[side][sex]||side;return `is the ${ped}${role} of`;}
 if(PARTNER_KINDS.includes(k))return k==='partner'?'is the partner of':'is the spouse of';
 if(SIBLING_KINDS.includes(k))return k.includes('half')||String(r.pedigree||'').includes('half')?'is a half-sibling of':'is a sibling of';
 return r.subject_id===id?`— ${relKind(r)} →`:`← ${relKind(r)} —`;};
const pillList=items=>{const ul=el('ul',undefined,'pills');for(const item of items){const li=el('li');li.append(item);ul.append(li);}return ul;};
const relativeIds=id=>[...new Set((relationsByPerson.get(id)||[]).map(r=>r.subject_id===id?r.object_id:r.subject_id))];
const personLink=p=>{const a=el('a',name(p));if(links[p.id])a.setAttribute('href',links[p.id]);return a;};
const announce=t=>{const s=$('#site-status');if(s)s.textContent=t;};
const empty=t=>el('p',t,'empty-state');
const field=(label,control)=>{const l=el('label',label);l.append(control);return l;};
const option=(value,text)=>{const n=el('option',text);n.value=value;return n;};
const select=(items)=>{const n=el('select');items.forEach(([v,t])=>n.append(option(v,t)));return n;};
const menu=$('#menu-toggle');
const sidebar=$('#site-sidebar');
if(menu&&sidebar){
 const phone=window.matchMedia('(max-width: 760px)');
 const standalone=document.querySelector('.line-continuous,.lineage-presentation');
 const drawer=()=>phone.matches||!!standalone;
 if(standalone){
  const bar=standalone.querySelector('.line-bar');
  if(bar)$('.site-header .site-breadcrumb')?.replaceWith(bar);
 }
 let openedBy=null;
 const setMenu=(open,{focus=false}={})=>{
  const value=Boolean(open&&drawer());
  const wasOpen=sidebar.classList.contains('menu-open');
  menu.setAttribute('aria-expanded',String(value));
  sidebar.classList.toggle('menu-open',value);
  document.body.classList.toggle('menu-shown',value);
  if(document.body.classList.contains('reader-ready')){
   sidebar.inert=drawer()&&!value;
   $('.site-content').inert=value;
  }
  if(value&&!wasOpen)sidebar.querySelector('.nav-home')?.focus();
  if(!value&&wasOpen)sidebar.dispatchEvent(new Event('menuclosed'));
  if(focus&&value===false&&openedBy){openedBy.focus();openedBy=null;}
 };
 for(const closer of $$('.nav-close,.nav-scrim'))closer.onclick=()=>setMenu(false,{focus:true});
 menu.addEventListener('click',()=>{
  const open=menu.getAttribute('aria-expanded')!=='true';
  if(open)openedBy=menu;
  setMenu(open);
 });
 document.addEventListener('keydown',event=>{if(event.key==='Escape'&&menu.getAttribute('aria-expanded')==='true'){event.preventDefault();setMenu(false,{focus:true});}});
 document.addEventListener('pointerdown',event=>{
  if(menu.getAttribute('aria-expanded')==='true'&&!sidebar.contains(event.target)&&!menu.contains(event.target)&&!event.target.closest('.nav-scrim'))setMenu(false);
 });
 sidebar.addEventListener('click',event=>{if(event.target.closest('a')&&drawer())setMenu(false);});
 const sync=()=>setMenu(menu.getAttribute('aria-expanded')==='true');
 if(sidebar.querySelector('.nav-close'))document.body.classList.add('reader-ready');
 sync();
 phone.addEventListener?.('change',sync);
 window.addEventListener('resize',sync,{passive:true});
}
const view=document.body.dataset.view;

// Catalogue: retain the complete server-rendered table and filter its rows.
// A large site writes only a placeholder into its person menus; fill them from the data.
function fillPeople(menu){if(menu.options.length>1)return;const sorted=[...people].sort((x,y)=>name(x).localeCompare(name(y))||x.id.localeCompare(y.id));const fragment=document.createDocumentFragment();sorted.forEach(p=>fragment.append(option(p.id,name(p))));menu.append(fragment);}
// Older addresses can carry a public external ID or a complete name.
// Never collapse namesakes or assign a shared identifier to the first profile.
const personIdentifiers=p=>[p.id,p.external_id,...(p.alternate_ids||[]),...(p.external_ids||[]).map(r=>r.value)].filter(Boolean);
let addressIndex;
function personId(value){
 if(!value)return null;
 if(personBy.has(value))return value;
 const key=fold(value.trim());
 if(!addressIndex){
  const identifiers=new Map(),names=new Map();
  const add=(index,k,id)=>{
   if(!k)return;
   const word=fold(k.trim());
   index.set(word,index.has(word)&&index.get(word)!==id?null:id);
  };
  for(const p of people){
   for(const id of personIdentifiers(p))add(identifiers,id,p.id);
   if(p.display_name)add(names,p.display_name,p.id);
   for(const n of p.names||[])add(names,n.value,p.id);
  }
  addressIndex={identifiers,names};
 }
 const {identifiers,names}=addressIndex;
 return (identifiers.has(key)?identifiers.get(key):names.get(key))||null;
}
// ?a= and ?b= (a dossier's explore links) preselect people once the menus are filled; with only one chosen, the other menu takes focus.
function preselect(a,b){const params=new URLSearchParams(location.search);for(const [menu,key] of [[a,'a'],[b,'b']]){const id=personId(params.get(key)||(key==='a'?params.get('person'):null));if(id)selectPerson(menu,id);}if(!a.value!==!b.value)(a.value?b:a).focus();}
// Family link kinds, as site.py groups them.
// What each catalogue record is filtered on, from the shared data in one pass: name parts, relatives' names by
// relationship, years, places by event, regions, the studies, record types and qualities the build listed, family
// flags, the surname tests and pending tree changes. A disproved link counts for nothing here.
const SUFFIX=/(?:^|[\s,])(?:jr|jnr|junior|sr|snr|senior|ii|iii|iv|esq)\.?$/i,CHANGE_RANK={documented:4,probable:3,possible:2,disproved:1,unknown:0};
const relativeIndex=()=>window.GenealogyReader.familyIndex(personBy,relationships,r=>assess(r).level);
const givenPart=names=>fold(names.map(n=>n.given||String(n.value||'').replace(n.surname||'\0','')).join(' '));
const surnamePart=names=>fold(names.map(n=>n.surname).filter(Boolean).join(' '));
function surnameFacets(surname){
 const surnames=list=>list.map(n=>n.surname||'').filter(Boolean);
 // At birth: the names recorded as birth names, else every name; current: the last name not recorded as a birth name.
 const atBirth=p=>{const n=p?.names||[],b=n.filter(x=>x.kind==='birth');return surnames(b.length?b:n);};
 const current=p=>{const n=p?.names||[],o=n.filter(x=>x.kind!=='birth');return surnames((o.length?o:n).slice(-1));};
 const target=surname?norm(canonical(surname)):'',isTarget=s=>!!target&&norm(canonical(s))===target;
 const marriedInto=(p,partners)=>p.sex==='F'&&!atBirth(p).some(isTarget)&&
  (p.names?.some(n=>n.kind==='married'&&isTarget(n.surname))||partners.some(s=>atBirth(personBy.get(s)).some(isTarget)));
 const suffix=p=>(p.names||[]).map(n=>String(n.value||'').trim().match(SUFFIX)?.[0].replace(/^[\s,]+/,'')).find(Boolean)||'';
 return {atBirth,current,isTarget,marriedInto,suffix};
}
function catalogueFacets(records,surname){
 const {parentsOf,relatives}=relativeIndex();
 const names=id=>fold((personBy.get(id)?.names||[]).map(n=>n.value).join(' '));
 const {atBirth,current,isTarget,marriedInto,suffix}=surnameFacets(surname);
 // Family branch: the earliest-born ancestor up the parent links (the person themselves when none is recorded).
 const roots=new Map,born=id=>year(vitalRecord(personBy.get(id),'birth')?.date)??Infinity;
 const root=id=>{
  const path=new Set(),stack=[];
  const push=here=>{path.add(here);stack.push({id:here,next:0,parents:parentsOf.get(here)||[],up:[]});};
  if(!roots.has(id))push(id);
  while(stack.length){
   const frame=stack[stack.length-1];
   if(frame.next<frame.parents.length){
    const key=frame.parents[frame.next++].object_id;
    if(path.has(key))continue;
    if(roots.has(key))frame.up.push(roots.get(key));else push(key);
    continue;
   }
   const best=frame.up.sort((a,b)=>born(a)-born(b)||codeOrder(name(personBy.get(a)),name(personBy.get(b)))||codeOrder(a,b))[0]||frame.id;
   roots.set(frame.id,best);stack.pop();path.delete(frame.id);
   if(stack.length)stack[stack.length-1].up.push(best);
  }
  return roots.get(id);
 };
 const confidence=v=>data.site?.grade_confidence?.[v]||v;
 for(const r of records){const p=r.p;if(!p)continue;const id=p.id,ev=pe(p).sort(byDate),nm=p.names||[],placeOf=eventPlace;
  const at=test=>[...new Set(ev.filter(test).map(placeOf).filter(Boolean))],recorded=at(()=>true);
  const rel=relatives(id);
  const birthNames=atBirth(p),[birth,death]=vitalDates(p);
  Object.assign(r,{sex:p.sex||'',birth:vitalYear(birth?.date),death:vitalYear(death?.date),
   birthLabel:eventDate(birth,''),deathLabel:eventDate(death,''),
   first:givenPart(nm),last:surnamePart(nm),lastBirth:fold(birthNames.join(' ')),lastCurrent:fold(current(p).join(' ')),full:fold([...nm.map(n=>n.value),p.display_name].filter(Boolean).join(' ')),
   relatives:Object.fromEntries(Object.entries(rel).map(([k,ids])=>[k,ids.map(names)])),
   where:{record:recorded.map(norm),birth:at(e=>e.kind==='birth').map(norm),death:at(e=>e.kind==='death').map(norm),marriage:at(e=>/^marriage/.test(e.kind||'')).map(norm),bio:p.notes?[norm(p.notes)]:[]},
   regions:new Set([...[...new Set(ev.map(e=>placeBy.get(e.place_id)).filter(Boolean))].map(p=>regionOfPlace(p)),...(ev.length&&!recorded.length?['Location unknown']:[])]),
   studies:new Set(p.study_ids||[]),types:new Set(p.record_types||[]),qualities:new Set(p.qualities||[]),
   spouses:rel.spouse,missingFather:!rel.father.length,missingMother:!rel.mother.length,children:rel.child.length>0,partner:rel.spouse.length>0,
   bornSurname:birthNames.some(isTarget),
   marriedSurname:marriedInto(p,rel.spouse),
   suffix:!!suffix(p),external:!!p.external_id,
   changes:(p.changes||[]).map(([relation,action,after,significance,estimate])=>({relation,action,after,significance:significance??null,estimate:estimate??null,rank:CHANGE_RANK[confidence(after)]??0})),branch:root(id)});}
}
// Type-to-find over a person menu (combobox and listbox). The menu stays the real control: a choice sets it and fires change.
// Past 300 people (site.py's INLINE_LIMIT) a full menu is a long scroll, so it folds away under a details.
let pickerCount=0;
const pickerSync=new WeakMap();
// A drawing may select a person without firing a change event and redrawing
// the entire workspace. Keep the native select's value property intact.
function selectPerson(menu,id){menu.value=id;pickerSync.get(menu)?.();}
function picker(menu,label,{hide=false,placeholder='Type a name or ID'}={}){
 if(!menu||'picker' in menu.dataset||!people.length)return;menu.dataset.picker='';fillPeople(menu);
 const n=++pickerCount,large=people.length>300,focused=document.activeElement===menu,holder=menu.closest('label')||menu;
 const box=el('div',undefined,'person-picker'),wrap=el('div',undefined,'picker-field'),input=el('input'),list=el('ul',undefined,'picker-list'),status=el('p',undefined,'picker-status');
 input.type='search';input.id=`picker-${n}`;list.id=`picker-${n}-list`;list.hidden=true;list.setAttribute('role','listbox');list.setAttribute('aria-label',`Matches for ${label.toLowerCase()}`);status.setAttribute('role','status');
 for(const [k,v] of [['role','combobox'],['aria-autocomplete','list'],['aria-expanded','false'],['aria-controls',list.id],['autocomplete','off'],['spellcheck','false'],['placeholder',placeholder]])input.setAttribute(k,v);
 holder.before(box);wrap.append(field(label,input),list);box.append(wrap,status);
 // A form page keeps its menu for the form and for no-JS readers, out of sight: the box is the one control.
 if(hide){holder.hidden=true;box.append(holder);}else if(large){const more=el('details',undefined,'picker-menu');more.append(el('summary','or choose from the list'),holder);box.append(more);}else box.append(holder);
 if(focused)(large||hide?input:menu).focus();
 // Names, the ID and each name's canonical surname, folded, so any listed spelling finds the person.
 let index,matches=[],active=-1;
 const entries=()=>index||(index=[...people].sort((x,y)=>name(x).localeCompare(name(y))||x.id.localeCompare(y.id)).map(p=>({p,first:fold(name(p)),text:fold([...(p.names||[]).map(x=>x.value),name(p),...personIdentifiers(p),...(p.names||[]).map(x=>canonical(x.surname))].join(' '))})));
 let editing=false;
 const sync=()=>{if(!editing){const p=personBy.get(menu.value);input.value=p?name(p):'';status.textContent='';}};
 pickerSync.set(menu,sync);
 const close=()=>{list.hidden=true;input.setAttribute('aria-expanded','false');input.removeAttribute('aria-activedescendant');active=-1;};
 const move=i=>{active=i;[...list.children].forEach((li,j)=>li.setAttribute('aria-selected',String(j===i)));const li=list.children[i];if(li){input.setAttribute('aria-activedescendant',li.id);li.scrollIntoView?.({block:'nearest'});}};
 const choose=p=>{menu.value=p.id;menu.dispatchEvent(new Event('change',{bubbles:true}));close();status.textContent=`${name(p)} chosen.`;};
 function search(){const words=fold(input.value).trim().split(/\s+/).filter(Boolean);if(!words.length){matches=[];list.replaceChildren();close();status.textContent='';return;}
  // Resolve a unique ID or full name before truncating the suggestions.
  const exact=personId(input.value.trim());
  const rank=e=>e.p.id===exact?-1:e.first.startsWith(words[0])?0:e.first.split(/\s+/).some(t=>t.startsWith(words[0]))?1:2;
  const found=entries().filter(e=>words.every(w=>e.text.includes(w))).map(e=>[rank(e),e]).sort((x,y)=>x[0]-y[0]).map(([,e])=>e);matches=found.slice(0,12);
  const names=new Map;matches.forEach(e=>names.set(name(e.p),(names.get(name(e.p))||0)+1));
  list.replaceChildren(...matches.map((e,i)=>{const li=el('li');li.id=`${list.id}-${i}`;li.setAttribute('role','option');const span=lifespan(e.p),meta=[span,names.get(name(e.p))>1||!span?e.p.id:''].filter(Boolean).join(' · ');li.append(el('span',name(e.p)));if(meta)li.append(el('span',meta,'meta'));
   li.addEventListener('mousedown',ev=>ev.preventDefault());li.addEventListener('click',()=>choose(e.p));return li;}));
  if(matches.length){list.hidden=false;input.setAttribute('aria-expanded','true');move(0);}else close();
  status.textContent=!found.length?'No public person matches.':`${found.length.toLocaleString()} match${found.length===1?'':'es'}${found.length>matches.length?`, the first ${matches.length} shown; keep typing to narrow`:''}. Up and down arrows to move, Enter to choose.`;}
 input.addEventListener('input',()=>{
  // Editing a chosen name invalidates the old comparison while the new search is in progress.
  if(menu.value&&menu.form?.matches('[data-person-form]')){
   menu.value='';editing=true;
   try{menu.dispatchEvent(new Event('change',{bubbles:true}));}finally{editing=false;}
  }
  search();
 });
 input.addEventListener('blur',close);
 input.addEventListener('keydown',e=>{if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();if(list.hidden){search();return;}if(matches.length)move((active+(e.key==='ArrowDown'?1:-1)+matches.length)%matches.length);}
  else if(e.key==='Enter'&&!list.hidden&&matches[active]){e.preventDefault();choose(matches[active].p);}
  else if(e.key==='Escape'&&!list.hidden){e.preventDefault();close();}});
 menu.addEventListener('change',sync);sync();
}
// The catalogue's research table, row for row as site.py's catalogue_row writes it: the person and their record id (or first
// external id), their first recorded birth and death (the date as written, and the place), and their spouses, fathers and
// mothers, each with the link's own assessment badge. Rejected links are left out; a parent without a recorded sex is
// listed under Father as "Parent". A large site builds its rows here from the shared data.
const APPROXIMATE=/^\s*(?:ABOUT|ABT|CALCULATED|CAL|ESTIMATED|EST|CIRCA|CA|C|BEFORE|BEF|AFTER|AFT|BETWEEN|BET|FROM|TO|INT)(?![A-Z])/i;
const codeOrder=(a,b)=>a<b?-1:a>b?1:0;
const upper=s=>s.charAt(0).toUpperCase()+s.slice(1);
// labels.parent_role: "Father", "Step-mother", "Adoptive parent".
const parentRole=(r,sex)=>{const kind=String(r.kind).toLowerCase();
 const base=['father','mother'].includes(kind)?kind:sex==='M'?'father':sex==='F'?'mother':'parent';
 const p=String(r.pedigree||(kind==='adoptive_parent'?'adopted':'')).toLowerCase();if(!p||p==='birth')return upper(base);const q=p==='adopted'?'adoptive':p;return q==='step'?`Step-${base}`:`${upper(q)} ${base}`;};
const dateShade=d=>!year(d)?'':APPROXIMATE.test(d)?'date-approx':'date-exact';
const locatedPlace=p=>typeof p?.latitude==='number'&&typeof p.longitude==='number'&&Number.isFinite(p.latitude)&&Number.isFinite(p.longitude)&&Math.abs(p.latitude)<=90&&Math.abs(p.longitude)<=180;
const FACTS=new Map,NO_FACTS={birth:{date:'',place:''},death:{date:'',place:''},spouses:[],fathers:[],mothers:[]};
function catalogueFacts(p){
 if(!p)return NO_FACTS;if(FACTS.has(p.id))return FACTS.get(p.id);
 const ev=pe(p),vital=kind=>{
  const event=vitalRecord(p,kind,ev);
  return{date:event?.date||'',place:eventPlace(event),placeId:event?.place_id};
 };
 const kind=r=>String(r.kind||'').toLowerCase();
 // In name order, each relative once.
 const links=(test,other)=>{const seen=new Set;return (relationsByPerson.get(p.id)||[]).filter(r=>inPublicTree(r)&&test(r)).map(r=>({r,id:other(r)})).filter(x=>x.id!==p.id&&personBy.has(x.id))
  .sort((a,b)=>codeOrder(name(personBy.get(a.id)),name(personBy.get(b.id)))||codeOrder(a.r.id,b.r.id)).filter(x=>!seen.has(x.id)&&seen.add(x.id));};
 const spouses=links(r=>PARTNER_KINDS.includes(kind(r)),r=>r.subject_id===p.id?r.object_id:r.subject_id),fathers=[],mothers=[];
 for(const x of links(r=>PARENT_KINDS.includes(kind(r))&&r.subject_id===p.id,r=>r.object_id)){const role=parentRole(x.r,personBy.get(x.id).sex),mother=role.toLowerCase().endsWith('mother');(mother?mothers:fathers).push({...x,role:role===(mother?'Mother':'Father')?'':role});}
 const facts={birth:vital('birth'),death:vital('death'),spouses,fathers,mothers};FACTS.set(p.id,facts);return facts;
}
// The dossier's relationship badge: grade or confidence, estimate and tree mark, linked to its guide entry.
const kinBadge=r=>{const nodes=relBadges(r);for(const k of ['confidence','grade','tree_status'])if(r[k])nodes[0].setAttribute(`data-${k.replace('_','-')}`,r[k]);return nodes;};
// Under the name, as site.py's update_note writes it: "Needs updated on WikiTree · significance 55" and a chip per pending change.
const CHANGE_FAMILY={documented:'documented',probable:'probable',possible:'possible',disproved:'conflict'};
function updateNote(p){
 const changes=p.changes||[];if(!changes.length)return[];const top=Math.max(-1,...changes.map(c=>Number.isInteger(c[3])?c[3]:-1));
 const chips=el('span',undefined,'update-chips');
 for(const [relation,action,after,,estimate] of changes){const graded=Object.hasOwn(GRADES,after),anchor=graded?`grade-${after}`:`confidence-${String(after||'unknown').toLowerCase()}`;
  const words=action!=='regrade'?`${relation} ${action==='add'?'added':'replaced'}`:`${relation} now ${graded?GRADES[after]:({...CONFIDENCE,unknown:'Unassessed'})[after]||after}${Number.isInteger(estimate)?` ${estimate}%`:''}`;
  const chip=badgeEl(words,anchor,CHANGE_FAMILY[graded?data.site?.grade_confidence?.[after]:anchor.slice(11)]||'unassessed');chip.classList.add('update-chip');chips.append(chip);}
 return[el('span',`Needs updated on ${data.site?.tree_name||'the tree'}${top>=0?` · significance ${top}`:''}`,'update-line'),chips];
}
function catalogueRow(p){
 const f=catalogueFacts(p),tr=el('tr'),who=el('td');tr.dataset.personId=p.id;tr.dataset.surname=canonical(surnameOf(p));
 const identifier=el('span',p.external_id||p.id,'record-id');
 if(p.profile_url){
  const link=el('a',p.external_id);link.href=p.profile_url;link.target='_blank';link.rel='noopener noreferrer';
  identifier.replaceChildren(link);
 }
 who.append(linkTo(p.id,name(p)),identifier,...updateNote(p));tr.append(who);
 for(const v of [f.birth,f.death]){const d=el('td',showDate(v.date)||'—'),shade=dateShade(v.date);if(shade)d.className=shade;tr.append(d,el('td',v.place||'—'));}
 for(const list of [f.spouses,f.fathers,f.mothers]){const td=el('td');if(!list.length)td.textContent='—';else if(list.every(x=>firm(x.r)))td.className='kin-firm';
  for(const x of list){const s=el('span',undefined,'kin');s.append(linkTo(x.id,name(personBy.get(x.id))));if(x.role)s.append(el('span',x.role,'kin-role'));s.append(' ',...kinBadge(x.r));td.append(s);}tr.append(td);}
 return tr;
}
function catalogue(){
 const host=$('[data-catalogue]'),form=$('[data-catalogue-form]');if(!host||!form)return;
 let rows=$$('tbody tr',host);if(!rows.length)rows=$$('[data-person-id]',host);
 // A large site writes out the first page only; everyone else comes from the shared data.
 const compact=rows.length>0&&Number(host.dataset.total||0)>rows.length&&people.length>rows.length;
 if(!rows.length)return;
 if(compact)$('[data-catalogue-pages]')?.setAttribute('hidden','');
 const search=$('[data-search]',form),F=n=>form.elements.namedItem(n);
 const tbody=rows[0].parentElement;let page=0;
 const linked=new Set();
 for(const r of relationships)if(inPublicTree(r)){linked.add(r.subject_id);linked.add(r.object_id);}
 const imported=new Set(list('imports').concat(list('import_provenance')).flatMap(i=>i.entity_ids||[]));
 const summary=p=>pe(p).sort(byDate).map(e=>`${e.kind}: ${eventDate(e,'date unknown')}`).join('; ');
 // A record filters and groups under its canonical surname; the row keeps the spelling as recorded. The search text is kept
 // folded ([names.variants] spellings as one) and as typed, for Exact name spelling.
 const record=(p,id,row,text)=>{const ev=p?pe(p):[];const related=p?relativeIds(p.id).map(id=>name(personBy.get(id))).join(' '):'';const cs=claimsByPerson.get(id)||[];const recorded=p?surnameOf(p):row?.dataset.surname||'';
  const all=[text,p?.notes,related,...ev.map(e=>[e.date,eventPlace(e),e.description].join(' ')),...cs.map(c=>`${c.predicate} ${c.value}`)].join(' ');
  return{row,p,recorded,surname:canonical(row?row.dataset.surname||'':recorded),norm:fold(all),raw:norm(all),years:ev.map(e=>year(e.date)).filter(n=>n!==null),supported:cs.some(c=>c.status==='supported'),original:cs.some(c=>c.status==='supported'&&(c.citation_ids||[]).some(id=>citationBy.get(id)?.quality==='original')),imported:imported.has(id)};};
 const records=(compact?people.map(p=>{const r=record(p,p.id,null,[name(p),...(p.names||[]).map(n=>n.value),...personIdentifiers(p),summary(p)].join(' '));Object.defineProperty(r,'row',{get(){return this._row||(this._row=catalogueRow(p));}});return r;})
  :rows.map((row,i)=>{const id=row.dataset.personId||row.dataset.id||people[i]?.id;return record(personBy.get(id),id,row,[row.dataset.searchText,row.textContent].join(' '));})).filter(r=>r.p);
 catalogueFacets(records,form.dataset.surname||'');
 const filters=window.GenealogyCatalogueFilters.mount({el,field,select,option,form,F,records,places,placeBy,locatedPlace,regionOfPlace,pe,norm,canonical,personBy});
 // The menus that grow with the case, filled from the data: regions, the studies naming someone listed, record types.
 const fill=(menu,items)=>{if(menu)menu.append(...items.map(([v,t])=>option(v,t)));};
 const regions=new Set(records.flatMap(r=>[...r.regions]));fill(F('region'),[...regions].sort((a,b)=>a.localeCompare(b)).map(v=>[v,v]));
 const naming=new Set(records.flatMap(r=>[...r.studies]));fill(F('study'),list('studies').filter(s=>naming.has(s.id)).sort((a,b)=>String(a.title).localeCompare(String(b.title))||codeOrder(a.id,b.id)).map(s=>[s.id,s.title||s.id]));
 const typeLabels=data.site?.source_type_labels||{},types=new Set(records.flatMap(r=>[...r.types]));fill(F('record_type'),[...types].map(v=>[v,typeLabels[v]||v]).sort((a,b)=>a[1].localeCompare(b[1])));
 // ?surname= (the surname links across the site): everyone grouped under one canonical surname, shown in the Name menu with a Remove button.
 const surnameCounts=new Map,spellings=new Map;records.forEach(r=>{if(!r.surname)return;surnameCounts.set(r.surname,(surnameCounts.get(r.surname)||0)+1);if(r.recorded&&r.recorded!==r.surname){if(!spellings.has(r.surname))spellings.set(r.surname,new Set);spellings.get(r.surname).add(r.recorded);}});
 const surnameLink={value:'',put(v){this.value=surnameCounts.has(canonical(v))?canonical(v):'';}},namePanel=$('#catalogue-filter-name',form),nameNote=el('p',undefined,'catalogue-surname-filter'),dropName=el('button','Remove');
 dropName.type='button';dropName.setAttribute('aria-label','Remove the surname filter');dropName.addEventListener('click',()=>{surnameLink.value='';changed();F('first')?.focus();});
 const showName=()=>{nameNote.hidden=!surnameLink.value;if(!surnameLink.value)return;const other=[...(spellings.get(surnameLink.value)||[])].sort((a,b)=>a.localeCompare(b)),n=surnameCounts.get(surnameLink.value);nameNote.replaceChildren(el('span',`Surname: ${surnameLink.value} (${n.toLocaleString()}${other.length?`, incl. ${other.join(', ')}`:''})`),' ',dropName);};
 // Gender is one radio group: a control with a value, like the others.
 const radios=$$('input[name="sex"]',form),gender={radios,get value(){return radios.find(b=>b.checked)?.value||'';},set value(v){const b=radios.find(x=>x.value===v);if(b)b.checked=true;}};
 // Relatives: one row per relationship, chosen in its menu; the page starts with one empty Spouse row. Without the script all five inputs show.
 const RELATIONS=['spouse','father','mother','child','sibling'],LABELS={spouse:'Spouse',father:'Father',mother:'Mother',child:'Child',sibling:'Sibling'};
 const holder=$('[data-relatives]',form),rowOf=k=>$(`.relative-row[data-relation="${k}"]`,holder),input=k=>F(k);
 const addRelative=el('button','+ Add relative','relative-add');addRelative.type='button';addRelative.id='catalogue-add-relative';holder?.after(addRelative);
 const shown=()=>$$('.relative-row',holder).filter(r=>!r.hidden).map(r=>r.dataset.relation);
 for(const k of RELATIONS){const row=rowOf(k);if(!row)continue;const pick=select(RELATIONS.map(v=>[v,LABELS[v]])),remove=el('button','Remove','relative-remove');pick.dataset.relativeSelect='';pick.setAttribute('aria-label',`Relationship (${LABELS[k].toLowerCase()} row)`);pick.value=k;
  remove.type='button';remove.dataset.relativeRemove='';remove.setAttribute('aria-label',`Remove ${LABELS[k].toLowerCase()}`);row.prepend(pick);row.append(remove);
  pick.addEventListener('change',()=>{const to=pick.value,target=rowOf(to);if(to===k||!target)return;
   // Changing the relationship moves the typed name to that relationship's own box.
   input(to).value=input(k).value;input(k).value='';holder.insertBefore(target,row);target.hidden=false;row.hidden=true;refresh();changed();$('[data-relative-select]',target).focus();});
  remove.addEventListener('click',()=>{const at=shown().indexOf(k),had=!!input(k).value;input(k).value='';row.hidden=true;sync();if(had)changed();const left=$$('.relative-row',holder).filter(r=>!r.hidden);($('input',left[Math.min(at,left.length-1)])||F('spouse')).focus();});}
 const refresh=()=>{const on=shown();for(const k of RELATIONS){const pick=$('[data-relative-select]',rowOf(k));if(!pick)continue;pick.value=k;[...pick.options].forEach(o=>{o.disabled=o.value!==k&&on.includes(o.value);});}addRelative.disabled=on.length>=RELATIONS.length;};
 // Rows with a name are always shown; reset also hides the empty ones, and an empty menu keeps one Spouse row.
 const sync=(reset=false)=>{if(!holder)return;for(const k of RELATIONS){const row=rowOf(k),has=!!input(k)?.value.trim();if(!row)continue;if(reset){row.hidden=!has;holder.append(row);}else if(has&&row.hidden){row.hidden=false;holder.append(row);}}
  if(!shown().length){const row=rowOf('spouse');row.hidden=false;holder.prepend(row);}refresh();};
 addRelative.addEventListener('click',()=>{const k=RELATIONS.find(v=>rowOf(v).hidden);if(!k)return;const row=rowOf(k);holder.append(row);row.hidden=false;refresh();$('[data-relative-select]',row).focus();});
 // Sorting: the Sort results menu and each column heading (a button); ?sort= keeps the choice, with -desc for descending.
 const heads=$$('thead th[data-sort]',host);
 const SORTS=[['relevance','Best match'],['priority','Update priority: new fathers first'],['significance','Update significance'],['father-changes','Father changes: highest confidence'],['name','Name A–Z'],['birth','Birth: oldest first'],['birth-desc','Birth: newest first'],['death','Death: oldest first'],['death-desc','Death: newest first'],['changes-desc','Relationship changes: highest confidence'],['changes','Relationship changes: lowest confidence']];
 const sort=select(SORTS),listed=new Set(SORTS.map(([v])=>v)),best=sort.options[0];sort.value='name';
 // A heading's other orders are offered while chosen, so the menu always names the order shown.
 for(const th of heads)for(const [v,t] of [[th.dataset.sort,`${th.textContent}: ascending`],[`${th.dataset.sort}-desc`,`${th.textContent}: descending`]])if(!listed.has(v)){const o=option(v,t);o.hidden=true;o.dataset.column='';sort.append(o);}
 const facts=r=>catalogueFacts(r.p),surnameAt=x=>x?surnameOf(personBy.get(x.id))||name(personBy.get(x.id)):'';
 // The update orders, each ascending with people lacking a pending change (or a pending father change) last: a pending father change
 // before any other, then the highest significance; the highest significance; the father change's new confidence, then its estimate.
 const top=(list,f)=>list.length?Math.max(-1,...list.map(f)):null,fathers=r=>r.changes.filter(c=>c.relation==='father'),sig=c=>c.significance??-1;
 const UPDATE_KEYS={priority:r=>r.changes.length?(fathers(r).length?0:1000)+100-top(r.changes,sig):null,significance:r=>{const s=top(r.changes,sig);return s===null||s<0?null:-s;},
  'father-changes':r=>{const s=top(fathers(r),c=>c.rank*1000+(c.estimate??-1));return s===null?null:-s;}};
 const KEYS={name:r=>name(r.p),birth:r=>vitalYear(facts(r).birth.date),death:r=>vitalYear(facts(r).death.date),'birth-place':r=>facts(r).birth.place,'death-place':r=>facts(r).death.place,
  spouse:r=>surnameAt(facts(r).spouses[0]),father:r=>surnameAt(facts(r).fathers[0]),mother:r=>surnameAt(facts(r).mothers[0]),changes:r=>r.changes.length?Math.max(...r.changes.map(c=>c.rank)):null,...UPDATE_KEYS};
 // A missing value sorts last either way; equal values fall back to name order.
 const compare=(a,b)=>typeof a==='number'&&typeof b==='number'?a-b:String(a).localeCompare(String(b));
 const missing=v=>v===null||v===undefined||v==='';
 heads.forEach(th=>{const b=el('button',undefined,'sort-button'),mark=el('span','','sort-mark');b.type='button';mark.setAttribute('aria-hidden','true');b.append(th.textContent,mark);th.replaceChildren(b);
  b.addEventListener('click',()=>{const k=th.dataset.sort;sort.value=sort.value===k?`${k}-desc`:k;changed();});});
 // The seven menus: each a details whose summary is a pill counting the filters on in it, with a Done button; one open at a time.
 const pillRow=$('.filter-pills',form);
 const pills=$$('details.filter-group',form).map(d=>{const s=$('summary',d),badge=el('span','','pill-count'),sr=el('span','','sr-only'),body=$('.filter-panel',d),head=el('div',undefined,'filter-panel-head'),done=el('button','Done');
  badge.setAttribute('aria-hidden','true');s.append(badge,sr);done.type='button';done.dataset.filterClose='';const h=$('h3',body);h.before(head);head.append(h,done);
  done.addEventListener('click',()=>{d.open=false;s.focus();});return{d,badge,sr};});
 namePanel?.querySelector('.filter-panel-head')?.after(nameNote);
 pills.forEach(g=>g.d.addEventListener('toggle',()=>{if(g.d.open)pills.forEach(o=>{if(o!==g)o.d.open=false;});}));
 // Escape closes the open menu, and so does a click elsewhere where the panel covers the results (site.css lays it out beneath the pills where it can).
 document.addEventListener('click',e=>pills.forEach(g=>{if(g.d.open&&!g.d.contains(e.target)&&getComputedStyle(g.d.lastChild).position==='absolute')g.d.open=false;}));
 document.addEventListener('keydown',e=>{const g=e.key==='Escape'&&pills.find(g=>g.d.open);if(g){g.d.open=false;g.d.querySelector('summary').focus();}});
 // The result toolbar: the total, Table / Map, Group (location, family branch, surname), the location detail and Sort results.
 const check=label=>{const box=el('input'),l=el('label',undefined,'check');box.type='checkbox';box.value='1';l.append(box,label);return[l,box];};
 const [locationLabel,byLocation]=check('Location'),[branchLabel,byBranch]=check('Family branch'),[surnameLabel,bySurname]=check('Surname'),grouping=el('fieldset',undefined,'catalogue-group');grouping.append(el('legend','Group'),locationLabel,branchLabel,surnameLabel);
 const byTree=el('input'),treeBox=el('section',undefined,'catalogue-one-tree');
 byTree.type='checkbox';
 byTree.name='groupTree';treeBox.id='catalogue-one-tree';treeBox.hidden=true;treeBox.setAttribute('aria-label','Family tree of catalogue matches');
 const treeModule=window.GenealogyCatalogueTree;
 const modes={location:byLocation,family:byBranch,surname:bySurname,tree:byTree};
 const groupBy=select([['none','None'],['location','Location'],['family','Family branch'],['surname','Surname'],
  ...(treeModule?[['tree','One tree']]:[]),['combined','Combine groups…']]);
 groupBy.id='catalogue-group-by';
 groupBy.setAttribute('aria-controls',host.id+' '+treeBox.id);
 let lineage;
 const detail=select([['1','Country'],['2','County / area'],['3','Townland / locality']]),detailLabel=field('Location detail',detail),sortLabel=field('Sort results',sort);detailLabel.className='catalogue-detail';sortLabel.className='catalogue-sort';
 const placeAt=(r,level)=>{const parts=facts(r).birth.place.split(',').map(s=>s.trim()).filter(Boolean);return parts.slice(-level).join(', ');};
 const branchName=id=>{const p=personBy.get(id),span=lifespan(p);return `Descendants of ${name(p)}${span?` (${span})`:''}`;};
 // Each grouping on gives a [key, heading] pair; the people are ordered by them in turn, a missing one last.
 const groupParts=r=>[...(byLocation.checked?[[placeAt(r,Number(detail.value)||1),'No birth place recorded']]:[]),...(byBranch.checked?[[r.branch,'']]:[]),...(bySurname.checked?[[r.surname,'No surname recorded']]:[])];
 const groupName=r=>groupParts(r).map(([k,none],i)=>byBranch.checked&&i===(byLocation.checked?1:0)?branchName(k):k||none).join(' · ');
 let groupRank;
 const groupOrder=(a,b)=>{const x=groupParts(a),y=groupParts(b);for(let i=0;i<x.length;i++){const branch=byBranch.checked&&i===(byLocation.checked?1:0),p=branch?branchName(x[i][0]):x[i][0],q=branch?branchName(y[i][0]):y[i][0];const d=(p?0:1)-(q?0:1)||groupRank(x[i][0],y[i][0],branch)||p.localeCompare(q)||codeOrder(x[i][0],y[i][0]);if(d)return d;}return 0;};
 const view=select([['table','Table'],['map','Map']]),tools=el('div',undefined,'catalogue-tools'),total=el('strong',undefined,'result-total'),options=el('div',undefined,'catalogue-result-options');
 const toolbar=el('div',undefined,'catalogue-result-toolbar'),settings=el('div',undefined,'catalogue-group-settings');
 const table=tbody.closest('table'),profiles=el('button',undefined,'catalogue-profiles-toggle');
 profiles.type='button';profiles.dataset.toggleProfiles='';profiles.setAttribute('aria-controls',host.id);
 const profileHeading=el('th','Profiles & updates','catalogue-profiles-heading');
 profileHeading.scope='col';
 let showProfiles=false;
 // Keep the static eight-column fallback intact. Move the existing links
 // and badges to their own column only when a reader asks to see them.
 function profileColumn(row){
  const who=row.cells[0],extra=row.cells[1];
  if(showProfiles&&!extra.classList.contains('catalogue-profiles')){
   const cell=row.insertCell(1);cell.className='catalogue-profiles';
   cell.append(...$$('.record-id,.update-line,.update-chips',who));
  }else if(!showProfiles&&extra.classList.contains('catalogue-profiles')){
   who.append(...extra.childNodes);extra.remove();
  }
 }
 profiles.addEventListener('click',()=>{showProfiles=!showProfiles;render();});
 options.append(profiles,field('Group by',groupBy));
 toolbar.append(total,options);
 settings.setAttribute('role','group');settings.setAttribute('aria-label','Table options');
 settings.append(grouping,detailLabel,filters.locationField,filters.familyField,sortLabel,filters.pageField);
 tools.append(toolbar,settings);
 // The map is a disclosure above the table. Its filters do not discard table grouping or a tree selection.
 const mapPanel=el('div',undefined,'catalogue-map-panel'),toggle=el('button',undefined,'catalogue-map-toggle');
 const action=el('span'),icon=svgEl('svg',{viewBox:'0 0 48 36',width:48,height:36,'aria-hidden':'true'});
 icon.append(svgEl('path',{d:'M2 8 16 3 32 8 46 3V28L32 33 16 28 2 33Z',fill:'#d1e5db',stroke:'currentColor'}),
  svgEl('path',{d:'M16 3 32 8V33L16 28Z',fill:'#f6f3dc',stroke:'currentColor'}),
  svgEl('path',{d:'M24 26Q16 17 16 11A8 8 0 1 1 32 11Q32 17 24 26Z',fill:'currentColor',stroke:'white'}),
  svgEl('circle',{cx:24,cy:11,r:3,fill:'white'}));
 toggle.type='button';toggle.id='catalogue-map-toggle';toggle.setAttribute('aria-controls','catalogue-map');
 toggle.append(icon,el('strong','Map of results'),action);
 const mapBox=el('section',undefined,'catalogue-map');mapBox.hidden=true;mapBox.setAttribute('aria-labelledby','catalogue-map-heading');mapBox.id='catalogue-map';
 mapPanel.append(toggle,mapBox);mapPanel.hidden=!places.some(locatedPlace);
 const placeUrls=Object.fromEntries(Object.entries(data.site?.place_urls||{}).map(([id,url])=>[id,window.GENEALOGY_SITE_DATA?root+url:url]));
 const mapHeading=el('h2','Map of filtered people','sr-only'),mapResults=el('div');
 mapHeading.id='catalogue-map-heading';
 mapBox.append(mapHeading,filters.mapControls,mapResults);
 let catalogueMap;
 function addresses(p){
  const scope=filters.mapEvents.value,locations=[];
  for(const e of pe(p)){
   if(scope!=='all'&&!(scope==='marriage'?/^marriage/.test(e.kind):scope===e.kind))continue;
   if(e.place_id)locations.push({place:placeBy.get(e.place_id),kind:upper(e.kind.replaceAll('_',' '))});
  }
  if(scope==='all'||scope==='record'){
   for(const claim of claimsByPerson.get(p.id)||[])for(const id of claim.citation_ids||[]){
    const citation=citationBy.get(id);
    if(citation?.place_id)locations.push({place:placeBy.get(citation.place_id),kind:'Cited record'});
   }
  }
  return locations;
 }
 function mapParents(p){
  const {fathers,mothers}=catalogueFacts(p);
  const weights={documented:4,probable:3,possible:2,unassessed:1};
  return [...fathers,...mothers].map(({id,r})=>({
   id,rank:weights[assess(r).family]||0,label:relLabel(r)
  }));
 }
 function drawMap(matching){
  if(!catalogueMap)catalogueMap=window.GenealogyCatalogueMap.mount(mapResults,{
   el,svgEl,name,norm,personLink,placeUrls,world:new URL('world.svg',scriptSource).href,
   filters,addresses,parents:mapParents,lifespan
  });
  catalogueMap.show(matching);
 }
 const count=el('p',undefined,'result-count');count.setAttribute('role','status');
 const clear=el('button','Clear');clear.type='button';clear.className='filter-clear';clear.setAttribute('aria-label','Clear search and filters');pillRow.append(clear);
 host.before(filters.chips,count,filters.years,mapPanel,tools,filters.fatherWork);
 const pager=el('div',undefined,'pagination'),info=el('span'),buttons=el('div'),prev=el('button','← Previous'),next=el('button','Next →');buttons.append(prev,next);pager.append(info,buttons);host.after(treeBox,pager);
 const words=v=>fold(v||'').trim().split(/\s+/).filter(Boolean),val=k=>F(k)?.value||'',on=k=>!!F(k)?.checked;
 const num=k=>{const v=val(k).trim();return v&&Number.isFinite(Number(v))?Number(v):null;};
 // Built once per render from the controls: one test for each record, every filter set having to match.
 function tester(q){const c={first:words(val('first')),last:words(val('last')),scope:val('last_scope'),full:words(val('name')),sex:gender.value,
   relatives:RELATIONS.map(k=>[k,words(val(k))]).filter(([,w])=>w.length),type:val('date_type'),place:norm(val('place')).trim().split(/\s+/).filter(Boolean),at:val('place_type'),
   exclude:val('exclude_place').split(/[,;]+/).map(t=>norm(t).trim()).filter(Boolean),region:val('region'),study:val('study'),kind:val('record_type'),quality:val('quality'),evidence:val('evidence'),
   change:[val('change_relationship'),val('change_action'),val('change_confidence')]};
  let lo=num('year_from'),hi=num('year_to');if(lo!==null&&hi!==null&&lo>hi)[lo,hi]=[hi,lo];
  const exact=on('exact'),flags=['born_surname','married_surname','suffix','missing_father','missing_mother','has_children','no_spouse','unlinked','no_external','needs_update'].filter(on);
  const FLAG={born_surname:r=>r.bornSurname,married_surname:r=>r.marriedSurname,suffix:r=>r.suffix,missing_father:r=>r.missingFather,missing_mother:r=>r.missingMother,has_children:r=>r.children,no_spouse:r=>!r.partner,unlinked:r=>!linked.has(r.p.id),no_external:r=>!r.external,needs_update:r=>r.changes.length>0};
  const [cr,ca,cc]=c.change,area=filters.predicate(c.at);
  if(val('radius'))c.place=[];
  return r=>{if(!(exact?q.every(v=>r.raw.includes(v)):q.every(v=>r.norm.includes(v))))return false;
   if(!c.first.every(w=>r.first.includes(w)))return false;
   if(c.last.length){const s=c.scope==='birth'?r.lastBirth:c.scope==='current'?r.lastCurrent:r.last;if(!c.last.every(w=>s.includes(w)))return false;}
   if(!c.full.every(w=>r.full.includes(w))||c.sex&&r.sex!==c.sex)return false;
   if(!c.relatives.every(([k,w])=>r.relatives[k].some(n=>w.every(x=>n.includes(x)))))return false;
   if(lo!==null||hi!==null){const ys=c.type==='birth'?[r.birth]:c.type==='death'?[r.death]:r.years;if(!ys.some(y=>y!==null&&(lo===null||y>=lo)&&(hi===null||y<=hi)))return false;}
   const text=c.at?r.where[c.at]:[...r.where.record,...r.where.bio];
   if(c.place.length&&!text.some(t=>c.place.every(w=>t.includes(w)))||!area(r))return false;
   if(c.exclude.some(x=>text.some(t=>t.includes(x))))return false;
   if(c.region&&!r.regions.has(c.region)||c.study&&!r.studies.has(c.study)||c.kind&&!r.types.has(c.kind))return false;
   if(c.quality&&!(c.quality==='tree_only'?!r.qualities.size:r.qualities.has(c.quality)))return false;
   if(c.evidence&&!(c.evidence==='supported'?r.supported:c.evidence==='original'?r.original:!r.supported))return false;
   if(surnameLink.value&&r.surname!==surnameLink.value||!flags.every(k=>FLAG[k](r)))return false;
   return !(cr||ca||cc)||r.changes.some(x=>(!cr||x.relation===cr)&&(!ca||(ca==='topology'?x.action==='add'||x.action==='replace':x.action===ca))&&(!cc||(cc==='unrated'?x.after==='unknown':x.after===cc)));};}
 // Best match: the name, then a record or external ID, then each word in a name, an ID or the birth year.
 const relevance=(r,q)=>{const phrase=q.join(' '),nm=fold(name(r.p)),ids=fold(personIdentifiers(r.p).join(' '));let s=nm===phrase?120:nm.includes(phrase)?70:0;if(ids.split(' ').includes(phrase))s+=180;
  for(const t of q){if(r.full.includes(t))s+=10;if(ids.includes(t))s+=24;if(/^\d{3,4}$/.test(t)&&String(r.birth)===t)s+=48;}return s;};
 function render(){const q=(on('exact')?v=>norm(v).trim().split(/\s+/).filter(Boolean):words)(search.value),matches=tester(q),filtered=records.filter(matches);
  // Best match is offered only while there is a query; without one the order falls back to name.
  best.hidden=!q.length;if(!q.length&&sort.value==='relevance')sort.value='name';
  [...sort.options].forEach(o=>{if('column' in o.dataset)o.hidden=o.value!==sort.value;});
  const desc=sort.value.endsWith('-desc'),column=desc?sort.value.slice(0,-5):sort.value,key=KEYS[column]||KEYS.name,grouped=byLocation.checked||byBranch.checked||bySurname.checked;
  const byName=(a,b)=>name(a.p).localeCompare(name(b.p)),scores=column==='relevance'?new Map(filtered.map(r=>[r,relevance(r,q)])):null;
  const size=Number(filters.perPage.value);
  if(grouped)groupRank=filters.ordering(filtered,byLocation.checked,byBranch.checked,r=>placeAt(r,Number(detail.value)||1));
  filtered.sort((a,b)=>{if(grouped){const g=groupOrder(a,b);if(g)return g;}if(scores)return scores.get(b)-scores.get(a)||byName(a,b);const x=key(a),y=key(b);if(missing(x)!==missing(y))return missing(x)?1:-1;const d=missing(x)?0:compare(x,y)*(desc?-1:1);return d||(column==='name'?0:byName(a,b));});
  heads.forEach(th=>{const on=th.dataset.sort===column;if(on)th.setAttribute('aria-sort',desc?'descending':'ascending');else th.removeAttribute('aria-sort');th.querySelector('.sort-mark').textContent=on?(desc?' ↓':' ↑'):' ↕';});
  const pages=Math.max(1,Math.ceil(filtered.length/size));page=Math.min(page,pages-1);const current=filtered.slice(page*size,(page+1)*size);
  // Grouped, a heading row starts each group on the page, counting everyone in it.
  const out=[],sizes=new Map;let last=null;if(grouped)filtered.forEach(r=>{const k=groupName(r);sizes.set(k,(sizes.get(k)||0)+1);});
  if(table){
   table.classList.toggle('catalogue-profiles-collapsed',!showProfiles);
   if(showProfiles)heads[0].after(profileHeading);else profileHeading.remove();
   profiles.textContent=(showProfiles?'Hide':'Show')+' profiles & updates';
   profiles.setAttribute('aria-expanded',String(showProfiles));
  }
  for(const r of current){
   if(grouped){
    const k=groupName(r);
    if(k!==last){
     last=k;
     const tr=el('tr',undefined,'group'),th=el('th',k),n=sizes.get(k);
     th.colSpan=(heads.length||8)+Number(showProfiles);th.scope='colgroup';
     th.append(el('span',` · ${n.toLocaleString()} ${n===1?'person':'people'}`,'meta'));
     tr.append(th);out.push(tr);
    }
   }
   if(table)profileColumn(r.row);
   out.push(r.row);
  }
  if(compact)tbody.replaceChildren(...out);else{const shown=new Set(current);records.forEach(r=>r.row.hidden=!shown.has(r));tbody.replaceChildren(...out,...records.filter(r=>!shown.has(r)).map(r=>r.row));}
  const map=view.value==='map',standalone=map&&filters.mapOnly.checked,tree=byTree.checked&&!standalone;
  const everyone=records.length.toLocaleString(),n=filtered.length,range=standalone?'shown on the map':tree?'shown in one tree':n?`${(page*size+1).toLocaleString()}–${(page*size+current.length).toLocaleString()} shown`:'none shown';
  count.textContent=idle()?`Browsing all ${everyone} people · ${range}`:`${n.toLocaleString()} ${n===1?'match':'matches'} of ${everyone} people · ${range}`;
  total.textContent=idle()?`All ${everyone} people`:`${n.toLocaleString()} result${n===1?'':'s'}`;
  info.textContent=`Page ${page+1} of ${pages}`;prev.disabled=page===0;next.disabled=page===pages-1;
  pills.forEach(g=>{const n=state.filter(([key,c])=>!KEEP.has(key)&&key!=='q'&&inside(c,g.d)&&value(c).trim()!==defaults.get(c)).length;g.badge.textContent=n?String(n):'';g.sr.textContent=n?` (${n} on)`:'';g.d.classList.toggle('active',n>0);});
  showName();detailLabel.hidden=!byLocation.checked;
  filters.years.classList.toggle('map-open',map);
  filters.syncYears();
  filters.updateChips(state,KEEP,value,defaults,(...controls)=>{
   for(const n of controls)put(n,defaults.get(n));sync(true);changed();
  },n=>{
   const panel=pills.find(g=>inside(n,g.d))?.d;
   pills.forEach(g=>g.d.open=g.d===panel);
   const target=n===surnameLink?dropName:n===gender?radios.find(r=>r.checked):n;
   (target||panel?.querySelector('summary')||search).focus();
  });
  host.hidden=standalone||tree;pager.hidden=standalone||tree;mapBox.hidden=!map;treeBox.hidden=!tree;
  toggle.setAttribute('aria-expanded',String(map));
  action.textContent=map?'Collapse map':'Expand map';
  tools.hidden=standalone;
  filters.fatherWork.hidden=standalone||!on('needs_update');
  detailLabel.hidden||=tree;
  filters.locationField.hidden=detailLabel.hidden;
  filters.familyField.hidden=tree||!byBranch.checked;
  filters.pageField.hidden=tree;
  grouping.hidden=groupBy.value!=='combined';
  profiles.hidden=tree||!table;
  settings.hidden=tree;
  if(tree){
   if(!lineage){
    const role=r=>{
     const k=String(r.kind||'').toLowerCase();
     if(PARTNER_KINDS.includes(k))return 'partner';
     if(SIBLING_KINDS.includes(k))return 'sibling';
     if(!PARENT_KINDS.includes(k))return '';
     if(k==='father'||k==='mother')return k;
     return ({M:'father',F:'mother'})[personBy.get(r.object_id)?.sex]||'parent';
    };
    lineage=treeModule.mount(treeBox,{records,links,name,relationships,assess,role,save:keep});
   }
   lineage.show(filtered);
  }
  if(map)drawMap(filtered);
 }
 // Every control lives in the page address under its form name (?q=&first=&sex=&year_from=…), so a filtered view can be shared; other parameters are kept.
 const named=['q','first','last','birthSurname','marriageSurname','county','parish','radius','last_scope','name','exact',...RELATIONS,'date_type','year_from','year_to','place_type','place','region','exclude_place','study','record_type','quality','evidence',
  'born_surname','married_surname','suffix','missing_father','missing_mother','has_children','no_spouse','unlinked','no_external','needs_update','change_relationship','change_action','change_confidence'];
 const state=[...named.filter(F).map(k=>[k,F(k)]),['sex',gender],['surname',surnameLink],['sort',sort],['group_location',byLocation],['group_branch',byBranch],['group_surname',bySurname],['groupTree',byTree],['location_detail',detail],['view',view],...filters.readerState];
 // How the people are shown, not which: kept by Clear. Older addresses' keys are read once and rewritten.
 const KEEP=new Set(['sort','group_location','group_branch','group_surname','groupTree','location_detail','view',...filters.readerState.map(([k])=>k)]),LEGACY=['page','birth_from','birth_to','death_from','death_to','no_parent'];
 const inside=(c,d)=>c===surnameLink?d.contains(namePanel):c===gender?d.contains(radios[0]):c.nodeType===1&&d.contains(c);
 const value=n=>n.type==='checkbox'?(n.checked?'1':''):n.value,defaults=new Map(state.map(([,n])=>[n,value(n)]));
 const put=(n,v)=>{if(n===surnameLink)n.put(v);else if(n.type==='checkbox')n.checked=v==='1';else if(n.tagName!=='SELECT'||[...n.options].some(o=>o.value===v))n.value=v;};
 const defaultView=form.dataset.defaultView;
 const incoming=catalogueQuery(location.search);
 const params=incoming.size?incoming:new URLSearchParams(defaultView||'');
 filters.restore(params);
 if(/^\d+$/.test(params.get('page')))page=Math.max(0,Number(params.get('page'))-1);
 if(treeModule)LEGACY.push(...treeModule.translate(params));
 else params.delete('groupTree');
 if(params.get('view')==='map'&&!places.some(locatedPlace))params.delete('view');
 for(const kind of ['death','birth'])if(!params.has('year_from')&&!params.has('year_to')&&(params.get(`${kind}_from`)||params.get(`${kind}_to`))){params.set('date_type',kind);params.set('year_from',params.get(`${kind}_from`)||'');params.set('year_to',params.get(`${kind}_to`)||'');}
 if(params.get('no_parent')==='1')for(const k of ['missing_father','missing_mother'])params.set(k,'1');
 for(const [key,n] of state){const v=params.get(key);if(v!==null)put(n,v);}
 const activeModes=Object.keys(modes).filter(k=>modes[k].checked);
 groupBy.value=byTree.checked?'tree':activeModes.length>1?'combined':activeModes[0]||'none';
 const idle=()=>state.every(([key,n])=>KEEP.has(key)||value(n).trim()===defaults.get(n));
 const keep=()=>{clear.hidden=idle();try{const u=new URL(location.href);[...state.map(([key])=>key),...LEGACY].forEach(key=>u.searchParams.delete(key));for(const [key,n] of state){if(view.value!=='map'&&key.startsWith('map'))continue;const v=value(n);if(v.trim()!==''&&v!==defaults.get(n))u.searchParams.append(key,v);}lineage?.write(u.searchParams,byTree.checked);
  if(page>0&&!host.hidden)u.searchParams.set('page',String(page+1));
  // A cleared search must stay clear after reloading or sharing its address.
  if(defaultView){
   u.searchParams.delete('all');
   if(!catalogueQuery(u.search).size)u.searchParams.set('all','1');
  }
  if(u.href!==location.href)history.replaceState(history.state,'',u.href);}catch(_){/* file:// pages may refuse a new address; the filters still work */}};
 const changed=()=>{page=0;render();keep();};
 groupBy.addEventListener('change',()=>{
  for(const [key,box] of Object.entries(modes)){
   if(groupBy.value!=='combined'||key==='tree')box.checked=key===groupBy.value;
  }
  changed();
 });
 for(const [,n] of state){if(n===surnameLink)continue;for(const c of n.radios||[n])c.addEventListener(c.tagName==='INPUT'&&!['checkbox','radio'].includes(c.type)?'input':'change',changed);}
 // Search (or Enter) closes the menus and, with a query, orders by best match; without the script the form is submitted.
 form.addEventListener('submit',e=>{e.preventDefault();pills.forEach(g=>{g.d.open=false;});if(search.value.trim())sort.value='relevance';changed();});
 clear.addEventListener('click',()=>{state.forEach(([key,n])=>{if(!KEEP.has(key))put(n,defaults.get(n));});sync(true);changed();search.focus();});
 toggle.addEventListener('click',()=>{
  view.value=view.value==='map'?'table':'map';
  if(view.value==='table')filters.mapOnly.checked=false;
  render();keep();
 });
 sync(true);prev.addEventListener('click',()=>{page--;render();keep();});next.addEventListener('click',()=>{page++;render();keep();});render();keep();
}
// The tree views' icons in the view switch: one stroked path each, drawn in the button's colour.
const VIEW_ICONS={timeline:'M2 10h16M5 5v10m5-8v6m5-8v10',dna:'M5 2c0 9 10 7 10 16M15 2C15 11 5 9 5 18M6 4h8M7 7h6M7 13h6M6 16h8',atlas:'M10 2.5a7.5 7.5 0 1 0 0 15 7.5 7.5 0 0 0 0-15zm0 4a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7zM10 2.5v4m0 7v4M2.5 10h4m7 0h4',
 whole:'M4 5h3v3H4zm9 0h3v3h-3zM8.5 13h3v3h-3zM5.5 8v2.5h9V8M10 10.5V13',family:'M7 4.5a2 2 0 1 1 0 .1zm6 0a2 2 0 1 1 0 .1zM3.5 11c0-1.7 1.6-3 3.5-3s3.5 1.3 3.5 3m-1 0c0-1.7 1.6-3 3.5-3s3.5 1.3 3.5 3M10 13v3.5',
 branches:'M10 17.5V11m0 0L5 7m5 4 5-4M5 7a2 2 0 1 0 0-4 2 2 0 0 0 0 4zm10 0a2 2 0 1 0 0-4 2 2 0 0 0 0 4z',hourglass:'M5 2.5h10M5 17.5h10M6 2.5c0 4 4 5 4 7.5s-4 3.5-4 7.5m8-15c0 4-4 5-4 7.5s4 3.5 4 7.5',
 sun:'M10 7a3 3 0 1 0 0 6 3 3 0 0 0 0-6zm0-4.5v2m0 11v2M2.5 10h2m11 0h2M4.7 4.7l1.4 1.4m7.8 7.8 1.4 1.4m0-10.6-1.4 1.4m-7.8 7.8-1.4 1.4',lanes:'M3 5.5h9m-9 4.5h13M3 14.5h7'};
const viewIcon=key=>{const svg=svgEl('svg',{class:'view-icon',viewBox:'0 0 20 20','aria-hidden':'true'});svg.append(svgEl('path',{d:VIEW_ICONS[key]||''}));return svg;};
// A detached copy keeps its own navigation. Each branch opens the same
// atlas and uses its existing scope filters, history and selection.
function offlineAtlas(menu,activate,current){
 const shell=$('.portable-shell'),rail=$('#atlas-rail'),toggle=$('[aria-controls="atlas-rail"]');
 if(!shell||!rail||!toggle)return;
 const heading=$('.tree-intro h1');
 if(heading){
  const title=el('div',undefined,'portable-title');
  heading.replaceWith(title);
  heading.textContent='A family, in all its branches.';
  title.append(heading,el('p','Follow the people, the places and the journeys between them.'));
 }
 const compact=matchMedia('(max-width:780px)');
 const close=el('button','Close navigation','portable-close');close.type='button';rail.prepend(close);
 function expand(on){
  toggle.setAttribute('aria-expanded',String(on));
  rail.hidden=!on;shell.classList.toggle('rail-open',on);
  $('.portable-page',shell).inert=compact.matches&&on;
  close.hidden=!compact.matches;
 }
 expand(!compact.matches);
 compact.addEventListener?.('change',()=>expand(!compact.matches));
 toggle.onclick=()=>{
  expand(rail.hidden);
  if(!rail.hidden&&compact.matches)rail.querySelector('button')?.focus();
 };
 function dismiss(){
  if(!compact.matches||rail.hidden)return;
  expand(false);toggle.focus({preventScroll:true});
 }
 close.onclick=dismiss;
 document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!rail.hidden&&compact.matches)dismiss();});
 document.addEventListener('click',e=>{if(!rail.contains(e.target)&&!toggle.contains(e.target))dismiss();});
 function command(holder,label,fn){
  const b=el('button',label);b.type='button';
  b.onclick=()=>{dismiss();fn();};holder.append(b);return b;
 }
 const nav=$('nav',rail);
 for(const key of ['atlas','branches','timeline','dna']){
  const mode=menu.get(key);if(!mode)continue;
  const b=command(nav,key==='atlas'?'Family atlas':mode.textContent,()=>mode.click());
  b.dataset.atlasView=key;b.prepend(viewIcon(key));
 }
 const atlas=()=>{
  if(!current()?.family)menu.get('atlas').click();
  return current();
 };
 $('.portable-search button').onclick=()=>{atlas();$('#atlas-search')?.focus();};
 $('[data-portable-export]').onclick=()=>{
  atlas();
  const box=$('.atlas-export');
  if(box){box.open=!box.open;$('summary',box).focus();}
 };
 const filter=$('input',rail),holder=$('#portable-groups');
 const groups=(data.site.atlas?.groups||[]).filter(g=>g[3]&&personBy.has(g[3]));
 const show=(limit=60)=>{
  const words=fold(filter.value).split(/\s+/).filter(Boolean);
  const matches=groups.filter(([title,,,id])=>words.every(w=>fold(title+' '+name(personBy.get(id))).includes(w)));
  holder.replaceChildren();
  for(const [title,,size,id] of matches.slice(0,limit)){
   const b=command(holder,title,()=>atlas()?.family?.(id));
   b.dataset.atlasFamily=id;
   b.append(el('small',size.toLocaleString()),el('span',name(personBy.get(id))));
  }
  if(matches.length>limit){
   const next=el('button','Show more branches');next.type='button';
   next.onclick=()=>{show(limit+60);holder.children[limit]?.focus();};holder.append(next);
  }
  if(!matches.length)holder.append(el('p',groups.length?'No matching branches.':'No linked branches.'));
  current()?.markFamily?.();
 };
 filter.oninput=()=>show();show();
 const saved=$('#portable-people');
 function savedProfiles(){
  saved.replaceChildren();
  const marked=people.filter(p=>window.GenealogyReader.hasSavedPerson?.(p.id));
  $('.portable-saved summary span').textContent=marked.length.toLocaleString();
  for(const p of marked)command(saved,name(p),()=>activate('atlas',p.id));
  if(!marked.length)saved.append(el('p','Save people from the directory to find them here.'));
 }
 window.addEventListener('genealogy:notebookchange',savedProfiles);savedProfiles();
}
function tree(){
 const output=$('#tree-output'),root=$('#tree-root');if(!output||!root)return;
 fillPeople(root);
 // The address can name the person and view in its query (?person=&view=) or its fragment (#view=branches&person=, a dossier's link).
 const asked=key=>new URLSearchParams(location.hash.slice(1)).get(key)||new URLSearchParams(location.search).get(key);
 const sun=()=>!asked('person')&&personId(asked('sun'));
 const modeFromAddress=()=>sun()?'sun':asked('view')==='family'&&['ancestors','descendants'].includes(asked('lens'))?'atlas':
  asked('view')==='lanes'&&!asked('person')?'timeline':
  ({all:'atlas',ydna:'dna'})[asked('view')]||asked('view');
 const requested=personId(asked('person'))||sun();if(requested)selectPerson(root,requested);
 // The page's workspace (site.py): a toolbar with the person search, the views and the zoom; the drawing; the person drawer.
 const toolbar=$('.tree-toolbar'),workspace=$('.tree-workspace');
 const controls=el('div',undefined,'tree-controls'),out=el('button','−'),inn=el('button','+'),reset=el('button','Fit tree'),help=el('span','Drag to pan · wheel or buttons to zoom','hint');out.setAttribute('aria-label','Zoom out');inn.setAttribute('aria-label','Zoom in');controls.append(out,inn,reset,help);
 let tx=0,ty=0,scale=1,group,svg,initial,mode=personId(new URLSearchParams(location.search).get('person'))?'family':'atlas',wholeController;
 function clearTreeBookmark(){
  if(!location.hash)return;
  try{history.replaceState(history.state,'',location.pathname+location.search);}
  catch(_){/* A local file may disallow changes to its address. */}
 }
 const modes=el('div',undefined,'tree-modes');modes.setAttribute('role','group');modes.setAttribute('aria-label','Tree view');const modeButtons=new Map;for(const [value,label] of [['atlas','Whole tree'],['branches','Branch cards'],['timeline','Timeline'],...(TREE_VIEWS.dna?[['dna','Y-DNA']]:[]),['whole','Network'],['family','Focus family'],['hourglass','Hourglass'],['sun','Family sun'],['lanes','Lanes']]){const button=el('button');button.append(viewIcon(value),label);button.dataset.treeView=value;button.setAttribute('aria-pressed',String(mode===value));button.addEventListener('click',()=>{mode=value;modeButtons.forEach((b,v)=>b.setAttribute('aria-pressed',String(v===mode)));if(value!=='atlas')clearTreeBookmark();draw();});modes.append(button);modeButtons.set(value,button);}if(toolbar)toolbar.append(modes,controls);else{output.before(controls);controls.before(modes);}
 // The selected person: a band above the title links to their other pages, and a drawer beside the drawing
 // holds their profile (atlas.js draws it). The atlas keeps its own panel, so neither shows there.
 const drawer=el('aside',undefined,'atlas-panel tree-drawer');drawer.hidden=true;drawer.setAttribute('aria-labelledby','tree-person');workspace?.append(drawer);
 const band=el('div',undefined,'tree-context');band.hidden=true;$('.tree-intro')?.before(band);
 let closedFor=null,drawerTab='overview';
 const hasPage=page=>window.GenealogyReader.nav.some(r=>r.u===page)||!!document.querySelector(`.site-sidebar a[href$="${page}"]`);
 function selection(){const id=root.value,p=mode!=='atlas'&&personBy.get(id);toolbar?.classList.toggle('tree-toolbar-atlas',mode==='atlas');
  const drawn=!!(p&&workspace&&closedFor!==id&&typeof window.GenealogyPersonPanel==='function');workspace?.classList.toggle('has-drawer',drawn);
  if(drawn)window.GenealogyPersonPanel(drawer,id,atlasHelpers(),{uid:'tree-person',tab:()=>drawerTab,setTab:key=>{drawerTab=key;},select:pid=>{selectPerson(root,pid);draw();drawer.querySelector('h3')?.focus();},
   selectLabel:who=>`Show ${who} in the tree`,close:()=>{closedFor=id;selection();},explore:pid=>openTreeView('branches',pid)});
  else{drawer.hidden=true;drawer.replaceChildren();}
  band.hidden=!p;band.replaceChildren();if(!p)return;
  const top=el('div',undefined,'tree-context-top'),title=el('div',undefined,'tree-context-title'),clear=el('button','Clear selection & show all','tree-context-clear');clear.type='button';
  title.append(el('span','Selected person','tree-context-label'),el('strong',name(p)),el('span',p.external_id||p.id,'tree-context-id'),el('p','The views below follow this selection. Use the links to read about this person elsewhere on the site.','tree-context-help'));
  clear.addEventListener('click',()=>{selectPerson(root,'');closedFor=null;modeButtons.get('atlas')?.click();});top.append(title,clear);
  const tabs=el('nav',undefined,'tree-context-tabs');tabs.setAttribute('aria-label',`About ${name(p)}`);const link=(href,words)=>{const a=el('a',words);a.href=href;tabs.append(a);};
  const page=links[p.id];if(page)link(page,'Overview');const here=el('span','Family tree');here.setAttribute('aria-current','page');tabs.append(here);
  const query='?person='+encodeURIComponent(p.id);
  for(const [path,label] of [['map','Map'],['events','Life events'],['records','Records'],['timeline','Timeline']]){
   if(hasPage(path+'.html'))link(path+'.html'+query,label);
  }
  if(page)link(`${page}#research`,'Research');
  if(hasPage('connections.html'))link(`connections.html?a=${encodeURIComponent(p.id)}`,'Find a connection');
  band.append(top,tabs);}
 // ?view=hourglass, sun or lanes opens that view (with ?person=, around that person).
 {const view=modeFromAddress();if(modeButtons.has(view)){mode=view;modeButtons.forEach((b,v)=>b.setAttribute('aria-pressed',String(v===mode)));}}
 // The atlas's "Explore this family" opens another view on its person.
 openTreeView=(value,id)=>{selectPerson(root,id);mode=value;modeButtons.forEach((b,v)=>b.setAttribute('aria-pressed',String(v===mode)));clearTreeBookmark();draw();modes.scrollIntoView?.({block:'nearest'});};
 if(portable)offlineAtlas(modeButtons,openTreeView,()=>wholeController);
 function transform(){group?.setAttribute('transform',`translate(${tx} ${ty}) scale(${scale})`);}
 for(const link of $$('.site-sidebar [data-jump-view]'))link.addEventListener('click',e=>{
  if(e.ctrlKey||e.shiftKey||e.altKey||e.metaKey||e.button!==0)return;
  const button=modeButtons.get(link.dataset.jumpView);
  if(!button)return;
  e.preventDefault();
  button.click();button.focus({preventScroll:true});
  toolbar?.scrollIntoView({block:'nearest'});
 });
 window.addEventListener('hashchange',()=>{
  const next=modeFromAddress();
  if(!modeButtons.has(next))return;
  const id=personId(asked('person'))||sun();
  if(next==='atlas')window.GenealogyAtlas?.resetAddress?.();
  if(id||next==='atlas')selectPerson(root,id||'');
  modeButtons.get(next).click();
 });
 function draw(){drawView();selection();
  if(portable)for(const b of $$('[data-atlas-view]'))b.setAttribute('aria-pressed',String(mode===b.dataset.atlasView));
  for(const a of $$('.site-sidebar [data-jump-view]')){
   if(mode===a.dataset.jumpView)a.setAttribute('aria-current','page');
   else a.removeAttribute('aria-current');
  }
  if(!['atlas','branches'].includes(mode)){
   const hash=new URLSearchParams({view:mode});if(root.value)hash.set('person',root.value);
   if(wholeController?.address)for(const [k,v] of wholeController.address())hash.set(k,v);
   try{history.replaceState(history.state,'',location.pathname+location.search+'#'+hash);}catch(_){}
  }
 }
 function drawView(){wholeController?.dispose();wholeController=null;output.replaceChildren();controls.hidden=['atlas','dna','timeline'].includes(mode);if(mode==='whole'){wholeController=wholeTree(output,root,()=>{mode='family';modeButtons.forEach((b,v)=>b.setAttribute('aria-pressed',String(v===mode)));draw();});return;}if(TREE_VIEWS[mode]){wholeController=TREE_VIEWS[mode](output,root,id=>{selectPerson(root,id);draw();});return;}const id=root.value||people[0]?.id;if(!personBy.has(id)){output.append(empty('No public people available to draw.'));return;}
 const nodes=new Map([[id,{id,depth:0}]]),edges=[];let frontier=[id];for(let depth=0;depth<3;depth++){const next=[];for(const n of frontier){for(const r of relationships){const sibling=SIBLING_KINDS.includes(r.kind);if(!inPublicTree(r)||!(sibling||['parent','father','mother','parent_child','child','biological_parent','adoptive_parent'].includes(r.kind)))continue;if(r.subject_id!==n&&r.object_id!==n)continue;const other=r.subject_id===n?r.object_id:r.subject_id;if(!personBy.has(other))continue;const d=nodes.get(n).depth+(sibling?0:r.subject_id===n?-1:1);if(!nodes.has(other)&&nodes.size<70){nodes.set(other,{id:other,depth:d});next.push(other);}if(nodes.has(other)&&!edges.some(e=>e.id===r.id))edges.push(r);}}frontier=next;}
 const columns=new Map;nodes.forEach(n=>{if(!columns.has(n.depth))columns.set(n.depth,[]);columns.get(n.depth).push(n);});let minD=Math.min(...columns.keys());columns.forEach((col,depth)=>col.forEach((n,i)=>{n.x=(depth-minD)*235+25;n.y=i*82+30;}));const width=(Math.max(...columns.keys())-minD+1)*235+25,height=Math.max(1,...[...columns.values()].map(c=>c.length))*82+30;
 const viewport=el('div',undefined,'tree-viewport');svg=svgEl('svg',{viewBox:`0 0 ${width} ${Math.max(height,270)}`,role:'img','aria-label':`Family connections around ${name(personBy.get(id))}`});group=svgEl('g');svg.append(group);edges.forEach(r=>{const a=nodes.get(r.subject_id),b=nodes.get(r.object_id);if(!a||!b)return;const side=a.x===b.x;group.append(svgEl('path',{d:side?`M${a.x+200},${a.y+27} C${a.x+228},${a.y+27} ${b.x+228},${b.y+27} ${b.x+200},${b.y+27}`:`M${a.x+100},${a.y+25} C${(a.x+b.x)/2+100},${a.y+25} ${(a.x+b.x)/2+100},${b.y+25} ${b.x+100},${b.y+25}`,class:`tree-edge ${SIBLING_KINDS.includes(r.kind)?'sibling':''} ${['documented','probable'].includes(r.confidence)?'':'uncertain'}`}));});nodes.forEach(n=>{const p=personBy.get(n.id),g=svgEl('g',{class:`tree-node ${n.id===id?'focus':''}`,transform:`translate(${n.x} ${n.y})`,tabindex:0,role:'button','aria-label':`Focus on ${name(p)}`});g.append(svgEl('rect',{width:200,height:55,rx:6}));const t=svgEl('text',{x:12,y:23});t.textContent=name(p).length>25?name(p).slice(0,24)+'…':name(p);const m=svgEl('text',{x:12,y:42,class:'node-meta'});m.textContent=dates(p).join(' – ');g.append(t,m);const focus=()=>{selectPerson(root,p.id);draw();};g.addEventListener('click',focus);g.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();focus();}});group.append(g);});viewport.append(svg);output.append(viewport);const note=el('p',`Showing ${nodes.size} people within three connection steps. Dashed lines mark uncertain relationships. Recorded connections are not proof.`,'hint');output.append(note);
 const branches=el('div',undefined,'branch-grid');relativeIds(id).forEach(rid=>{const p=personBy.get(rid);if(!p)return;const r=relationships.find(r=>(r.subject_id===id&&r.object_id===rid)||(r.object_id===id&&r.subject_id===rid));const c=el('div',undefined,'card');const m=el('p',`${relKind(r)} `,'meta');m.append(...relBadges(r));c.append(personLink(p),m);branches.append(c);});output.append(branches);if(mode==='branches'){viewport.hidden=true;note.textContent=`${branches.childElementCount} recorded relatives of ${name(personBy.get(id))}. Follow a dossier to inspect its sources and relationships.`;if(!branches.childElementCount)branches.append(empty('No public relatives are recorded for this person.'));}
 initial={tx:0,ty:0,scale:1};({tx,ty,scale}=initial);transform();let drag;svg.addEventListener('pointerdown',e=>{if(e.target.closest('.tree-node'))return;drag={x:e.clientX,y:e.clientY,tx,ty};svg.setPointerCapture(e.pointerId);});svg.addEventListener('pointermove',e=>{if(!drag)return;const rect=svg.getBoundingClientRect();tx=drag.tx+(e.clientX-drag.x)*width/rect.width;ty=drag.ty+(e.clientY-drag.y)*Math.max(height,270)/rect.height;transform();});svg.addEventListener('pointerup',()=>drag=null);svg.addEventListener('wheel',e=>{e.preventDefault();scale=Math.min(4,Math.max(.3,scale*(e.deltaY>0?.9:1.1)));transform();},{passive:false});
 }
 out.addEventListener('click',()=>{if(wholeController){wholeController.zoom(.8);return;}scale=Math.max(.3,scale/1.2);transform();});inn.addEventListener('click',()=>{if(wholeController){wholeController.zoom(1.25);return;}scale=Math.min(4,scale*1.2);transform();});reset.addEventListener('click',()=>{if(wholeController){wholeController.fit();return;}({tx,ty,scale}=initial);transform();});root.addEventListener('change',draw);draw();
}
function wholeTree(output,root,focusFamily){
 if(!people.length){output.append(empty('No public people available to draw.'));return {dispose(){},zoom(){},fit(){}};}
 const nodes=people.map(p=>({p,id:p.id,birth:year(dates(p)[0]),x:0,y:0})),byId=new Map(nodes.map(n=>[n.id,n])),parents=new Map(nodes.map(n=>[n.id,n.id]));
 const find=id=>{let r=id;while(parents.get(r)!==r)r=parents.get(r);while(parents.get(id)!==id){const next=parents.get(id);parents.set(id,r);id=next;}return r;};
 const edges=relationships.filter(inPublicTree);for(const r of edges){const a=find(r.subject_id),b=find(r.object_id);if(a!==b)parents.set(b,a);}
 const components=new Map;for(const n of nodes){const id=find(n.id);if(!components.has(id))components.set(id,[]);components.get(id).push(n);}const ordered=[...components.values()].sort((a,b)=>b.length-a.length||a[0].id.localeCompare(b[0].id));
 const target=Math.max(300,Math.sqrt(nodes.length)*24);let shelfX=25,shelfY=25,shelfH=0,maxX=0,maxY=0;
 for(const component of ordered){component.sort((a,b)=>(a.birth??Infinity)-(b.birth??Infinity)||name(a.p).localeCompare(name(b.p))||a.id.localeCompare(b.id));const radius=Math.max(18,Math.sqrt(component.length)*11),size=radius*2+40;if(shelfX>25&&shelfX+size>target){shelfX=25;shelfY+=shelfH;shelfH=0;}component.forEach((n,i)=>{const angle=i*2.3999632297,r=10*Math.sqrt(i);n.x=shelfX+radius+20+Math.cos(angle)*r;n.y=shelfY+radius+20+Math.sin(angle)*r;});shelfX+=size;shelfH=Math.max(shelfH,size);maxX=Math.max(maxX,shelfX);maxY=Math.max(maxY,shelfY+size);}
 const viewport=el('div',undefined,'tree-viewport whole-tree-viewport'),canvas=el('canvas');canvas.dataset.wholeTree='';canvas.tabIndex=0;canvas.setAttribute('role','img');canvas.setAttribute('aria-label',`Whole public tree: ${nodes.length} people in ${components.size} recorded relationship groups. Use the person selector and Focus family for an accessible alternative.`);viewport.append(canvas);
 const detail=el('div',undefined,'whole-tree-detail'),legend=el('p',`${nodes.length.toLocaleString()} people · ${edges.length.toLocaleString()} recorded relationships · ${components.size.toLocaleString()} connected groups. Each group uses a spiral ordered by recorded birth year; position is not a generation or date scale. Gold dots have unknown birth dates. Dashed lines indicate uncertain relationships. Disproved relationships are omitted.`,'hint');
 const instructions=el('p','Drag to pan; zoom with the wheel or buttons. Select a dot to inspect a person. Keyboard: arrows pan, +/− zoom. The person selector, Focus family view and recorded lists below provide text alternatives.','hint');instructions.id='whole-tree-instructions';canvas.setAttribute('aria-describedby',instructions.id);output.append(viewport,detail,legend,instructions);
 const known=nodes.filter(n=>n.birth!==null).map(n=>n.birth);let cutoff=Infinity;
 if(known.length){const bar=el('div',undefined,'toolbar'),slider=el('input');slider.type='range';slider.min=String(Math.min(...known));slider.max=String(Math.max(...known));slider.value=slider.max;slider.dataset.treeBirthYear='';const value=el('span',`Through ${slider.max} · unknown birth dates included`,'hint');bar.append(field('Recorded birth year',slider),value);output.insertBefore(bar,viewport);slider.addEventListener('input',()=>{cutoff=Number(slider.value);value.textContent=`Through ${cutoff} · unknown birth dates included`;schedule();});}
 let selected=byId.get(root.value)||nodes[0],scale=1,tx=0,ty=0,width=0,height=0,frame=0,dead=false;
 const context=canvas.getContext('2d');if(!context){viewport.replaceChildren(empty('Canvas is unavailable. Use Focus family or the recorded lists below.'));return{dispose(){},zoom(){},fit(){}};}
 const visible=n=>n.birth===null||n.birth<=cutoff;
 function inspect(n){selected=n;selectPerson(root,n.id);detail.replaceChildren();const c=el('div',undefined,'connection-person');c.append(personLink(n.p),el('span',` · ${shownDates(n.p).join(' – ')}`,'meta'));const button=el('button','Focus this family');button.addEventListener('click',focusFamily);detail.append(c,button);schedule();}
 function paint(){frame=0;if(dead)return;const dpr=Math.min(window.devicePixelRatio||1,2);width=viewport.clientWidth||800;height=viewport.clientHeight||520;if(canvas.width!==Math.round(width*dpr)||canvas.height!==Math.round(height*dpr)){canvas.width=Math.round(width*dpr);canvas.height=Math.round(height*dpr);}context.setTransform(dpr,0,0,dpr,0,0);context.clearRect(0,0,width,height);context.save();context.translate(tx,ty);context.scale(scale,scale);
 for(const uncertain of [false,true]){context.beginPath();context.strokeStyle=uncertain?'#a9b09c':'#7d9581';context.lineWidth=.7/Math.max(scale,.4);context.setLineDash(uncertain?[4/scale,3/scale]:[]);for(const r of edges){if((!['documented','probable'].includes(r.confidence))!==uncertain)continue;const a=byId.get(r.subject_id),b=byId.get(r.object_id);if(!visible(a)||!visible(b))continue;context.moveTo(a.x,a.y);context.lineTo(b.x,b.y);}context.stroke();}context.setLineDash([]);
 for(const n of nodes){if(!visible(n))continue;const x=n.x*scale+tx,y=n.y*scale+ty;if(x< -100||x>width+100||y< -25||y>height+25)continue;context.beginPath();context.fillStyle=n===selected?'#8e5e19':n.birth===null?'#af934f':'#234f3b';context.arc(n.x,n.y,(n===selected?5:3)/Math.max(.7,scale),0,Math.PI*2);context.fill();if(scale>2.2||n===selected){context.font=`${11/scale}px system-ui,sans-serif`;context.fillStyle='#233b32';context.fillText(name(n.p),n.x+7/scale,n.y-6/scale);}}
 context.restore();}
 function schedule(){if(!frame&&!dead)frame=requestAnimationFrame(paint);}
 function fit(){width=viewport.clientWidth||800;height=viewport.clientHeight||520;scale=Math.min((width-30)/maxX,(height-30)/maxY);tx=(width-maxX*scale)/2;ty=(height-maxY*scale)/2;schedule();}
 function zoom(factor,cx=width/2,cy=height/2){const next=Math.min(20,Math.max(.02,scale*factor)),ratio=next/scale;tx=cx-(cx-tx)*ratio;ty=cy-(cy-ty)*ratio;scale=next;schedule();}
 let drag;canvas.addEventListener('pointerdown',e=>{drag={x:e.clientX,y:e.clientY,tx,ty,moved:false};canvas.setPointerCapture(e.pointerId);});canvas.addEventListener('pointermove',e=>{if(!drag)return;const dx=e.clientX-drag.x,dy=e.clientY-drag.y;if(Math.abs(dx)+Math.abs(dy)>4)drag.moved=true;tx=drag.tx+dx;ty=drag.ty+dy;schedule();});canvas.addEventListener('pointerup',e=>{if(drag&&!drag.moved){const rect=canvas.getBoundingClientRect(),x=(e.clientX-rect.left-tx)/scale,y=(e.clientY-rect.top-ty)/scale;let nearest=null,distance=(12/scale)**2;for(const n of nodes){if(!visible(n))continue;const d=(n.x-x)**2+(n.y-y)**2;if(d<distance){nearest=n;distance=d;}}if(nearest)inspect(nearest);}drag=null;});canvas.addEventListener('pointercancel',()=>drag=null);canvas.addEventListener('wheel',e=>{e.preventDefault();const rect=canvas.getBoundingClientRect();zoom(e.deltaY>0?.88:1.14,e.clientX-rect.left,e.clientY-rect.top);},{passive:false});canvas.addEventListener('keydown',e=>{if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','+','=','-'].includes(e.key)){e.preventDefault();if(e.key==='ArrowLeft')tx+=35;if(e.key==='ArrowRight')tx-=35;if(e.key==='ArrowUp')ty+=35;if(e.key==='ArrowDown')ty-=35;if(e.key==='+'||e.key==='=')zoom(1.25);if(e.key==='-')zoom(.8);schedule();}});
 const observer=typeof ResizeObserver==='function'?new ResizeObserver(schedule):null;observer?.observe(viewport);inspect(selected);fit();return{zoom,fit,dispose(){dead=true;if(frame)cancelAnimationFrame(frame);observer?.disconnect();}};
}
// Hourglass, family sun and lanes read parent, child and partner links as the dossier does; disproved links are left out.
// The tree views share the catalogue's kind lists above.
const effectiveConfidence=r=>data.site?.grade_confidence?.[r?.grade]||r?.confidence;
// Same population as the coverage page. Either the explicit assessment
// or the project's grade can rule out a connection.
function inPublicTree(r){
 return r.subject_id!==r.object_id&&personBy.has(r.subject_id)&&personBy.has(r.object_id)&&
  r.confidence!=='disproved'&&effectiveConfidence(r)!=='disproved';
}
const firm=r=>['documented','probable'].includes(effectiveConfidence(r));
const bornIn=id=>year(dates(personBy.get(id))[0])??Infinity;
const byBirth=(a,b)=>bornIn(a)-bornIn(b)||name(personBy.get(a)).localeCompare(name(personBy.get(b)))||a.localeCompare(b);
let KIN=null;
function kin(){
 if(KIN)return KIN;const parents=new Map,children=new Map,partners=new Map;
 // A pair recorded twice is one link, shown at its firmer assessment.
 const add=(m,a,b,r)=>{if(!m.has(a))m.set(a,[]);const row=m.get(a),old=row.find(x=>x.id===b);if(!old)row.push({id:b,r});else if(!firm(old.r)&&firm(r))old.r=r;};
 for(const r of relationships){const k=String(r.kind||'').toLowerCase();if(!inPublicTree(r))continue;if(PARENT_KINDS.includes(k)){add(parents,r.subject_id,r.object_id,r);add(children,r.object_id,r.subject_id,r);}else if(PARTNER_KINDS.includes(k)){add(partners,r.subject_id,r.object_id,r);add(partners,r.object_id,r.subject_id,r);}}
 for(const m of [parents,children,partners])m.forEach(row=>row.sort((a,b)=>byBirth(a.id,b.id)));
 // A second proposed mother competes with the first, even if no
 // father is known. Other kinds of parentage do not compete for that role.
 const candidates=new Set();
 for(const family of parents.values()){
  const birth=family.filter(({r})=>String(r.pedigree||'birth').toLowerCase()==='birth'&&String(r.kind).toLowerCase()!=='adoptive_parent');
  if(birth.length<2)continue;
  const role=entry=>parentRole(entry.r,personBy.get(entry.id).sex);
  const roles=birth.map(role);
  const disputed=['Mother','Father'].filter(key=>roles.filter(value=>value===key).length>1);
  for(const entry of birth){
   const key=role(entry);
   if(!firm(entry.r)&&(disputed.includes(key)||(birth.length>2&&(key==='Parent'||!disputed.length))))candidates.add(entry.r);
  }
 }
 return KIN={parents,children,partners,candidates};
}
const candidate=r=>kin().candidates.has(r);
const NO_VIEW={zoom(){},fit(){},dispose(){}};
const ordinal=n=>n+(n%10===1&&n%100!==11?'st':n%10===2&&n%100!==12?'nd':n%10===3&&n%100!==13?'rd':'th');
const generationName=(g,up)=>g<4?(up?['Focus person','Parents','Grandparents','Great-grandparents']:['Focus person','Children','Grandchildren','Great-grandchildren'])[g]:`${ordinal(g-2)} great-${up?'grandparents':'grandchildren'}`;
const singular=s=>s.toLowerCase().replace(/ren$/,'').replace(/s$/,'');
const shorten=(s,n)=>s.length>n?s.slice(0,n-1)+'…':s;
// Pan and zoom for the SVG views, driven by the same −, + and Fit buttons as the whole tree; a drag starts off the people.
function svgPanZoom(svg,group,width,height){
 let tx=0,ty=0,scale=1,drag;const set=()=>group.setAttribute('transform',`translate(${tx} ${ty}) scale(${scale})`);
 // Account for the SVG's fitted viewBox, including letterboxing. A wide
 // generation can shrink a card below a pixel even at four times the fit.
 const units=rect=>rect.width&&rect.height?Math.max(width/rect.width,height/rect.height):1;
 function zoom(f,x=width/2,y=height/2){
  const max=Math.max(4,2*units(svg.getBoundingClientRect()));
  const next=Math.min(max,Math.max(.3,scale*f)),ratio=next/scale;
  tx=x-(x-tx)*ratio;ty=y-(y-ty)*ratio;scale=next;set();
 }
 function centre(x,y){
  scale=Math.max(1,units(svg.getBoundingClientRect()));
  tx=width/2-x*scale;ty=height/2-y*scale;set();
 }
 svg.addEventListener('pointerdown',e=>{if(e.button||e.target.closest('[tabindex],a'))return;drag={x:e.clientX,y:e.clientY,tx,ty};svg.setPointerCapture(e.pointerId);});
 svg.addEventListener('pointermove',e=>{if(!drag)return;const k=units(svg.getBoundingClientRect());tx=drag.tx+(e.clientX-drag.x)*k;ty=drag.ty+(e.clientY-drag.y)*k;set();});
 const stop=()=>drag=null;svg.addEventListener('pointerup',stop);svg.addEventListener('pointercancel',stop);
 svg.addEventListener('wheel',e=>{
  if(e.ctrlKey||!e.deltaY)return;
  e.preventDefault();
  const rect=svg.getBoundingClientRect(),k=units(rect);
  zoom(e.deltaY>0?.9:1.1,width/2+(e.clientX-rect.left-rect.width/2)*k,height/2+(e.clientY-rect.top-rect.height/2)*k);
 },{passive:false});
 return {zoom,centre,fit(){tx=ty=0;scale=1;set();},dispose(){}};
}
// The text version of a view: one list per heading, each person linked to their dossier with a button to centre the view on them.
function viewText(summary,groups,refocus){
 const d=el('details',undefined,'tree-text');d.append(el('summary',summary));
 for(const [heading,rows] of groups){if(!rows.length)continue;d.append(el('h2',heading));const ul=el('ul');for(const {id,note} of rows){const p=personBy.get(id),li=el('li');li.append(personLink(p));if(note)li.append(el('span',` · ${note}`,'meta'));if(refocus){const b=el('button','Centre here');b.setAttribute('aria-label',`Centre here on ${name(p)}`);b.addEventListener('click',()=>refocus(id));li.append(' ',b);}ul.append(li);}d.append(ul);}
 return d;
}
const activate=(node,act)=>{node.addEventListener('click',act);node.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();act();}});};

// Explicit sibling records and children of a common parent share one row.
// Keep the inference visible and avoid duplicating a sibling linked both ways.
function treeSiblings(id,parents,children,partners){
 const found=new Map();
 for(const {id:parent,r:link} of parents.get(id)||[]){
  for(const {id:other,r} of children.get(parent)||[]){
   if(other===id)continue;
   if(!found.has(other))found.set(other,{id:other,via:[]});
   found.get(other).via.push({parent,r,link});
  }
 }
 for(const r of relationsByPerson.get(id)||[]){
  if(!SIBLING_KINDS.includes(String(r.kind).toLowerCase())||!inPublicTree(r))continue;
  const other=r.subject_id===id?r.object_id:r.subject_id;
  if(other!==id&&personBy.has(other)){
   if(!found.has(other))found.set(other,{id:other,via:[]});
   found.get(other).r=r;
  }
 }
 for(const map of [parents,children,partners])for(const person of map.get(id)||[])found.delete(person.id);
 return [...found.values()].sort((a,b)=>byBirth(a.id,b.id));
}
function automaticDepth(id,children){
 // Limit the default fan of descendants. Individual lines can still be opened.
 let level=[id],depth=0;
 const seen=new Set(level);
 while(depth<3){
  const next=[];
  for(const parent of level)for(const child of children.get(parent)||[]){
   if(!seen.has(child.id)&&!candidate(child.r)){seen.add(child.id);next.push(child.id);}
  }
  if(!next.length||(depth>0&&next.length>11))break;
  depth++;level=next;
 }
 return Math.max(1,depth);
}
function hourglassControls(id,max,siblings,children,redraw){
 const hash=new URLSearchParams(location.hash.slice(1));
 const value=k=>hash.get(k)??new URLSearchParams(location.search).get(k);
 const depth=k=>/^\d+$/.test(value(k))?Math.min(max,Number(value(k))):2;
 const preference='genealogy-tree-direction:'+location.pathname;
 let saved;
 try{saved=localStorage.getItem(preference);}catch(_){}
 const state={up:depth('up'),down:depth('down'),auto:value('down')==='auto',limit:value('limit')==='240'?240:60,
  siblings:value('siblings')==='1',horizontal:(value('orient')||saved)==='h'};
 if(state.auto)state.down=automaticDepth(id,children);
 const bar=el('div',undefined,'hourglass-tools'),sync=[];
 const group=label=>{
  const box=el('div');box.setAttribute('role','group');box.setAttribute('aria-label',label);
  bar.append(box);return box;
 };
 const button=(box,caption,label,fn)=>{
  const b=el('button',caption);b.type='button';
  if(label)b.setAttribute('aria-label',label);
  b.onclick=fn;box.append(b);return b;
 };
 const address=()=>new URLSearchParams({up:state.up,down:state.auto?'auto':state.down,
  siblings:state.siblings?'1':'0',orient:state.horizontal?'h':'v',...(state.limit>60?{limit:state.limit}:{})});
 function change(side){
  for(const update of sync)update();
  redraw(side);
  const params=new URLSearchParams({view:'hourglass',person:id});
  for(const [k,v] of address())params.set(k,v);
  try{history.replaceState(history.state,'',location.pathname+location.search+'#'+params);}catch(_){}
 }
 for(const [key,label] of [['up','Ancestors'],['down','Descendants']]){
  const box=group(label),count=el('strong');
  box.append(el('span',label));
  const step=d=>{state[key]=Math.min(max,Math.max(0,state[key]+d));if(key==='down')state.auto=false;change(key);};
  const less=button(box,'−','Show one fewer generation of '+label.toLowerCase(),()=>step(-1));
  box.append(count);
  const more=button(box,'+','Show one more generation of '+label.toLowerCase(),()=>step(1));
  sync.push(()=>{count.textContent=state[key];less.disabled=!state[key];more.disabled=state[key]>=max;});
  if(key==='down'){
   const auto=button(box,'Auto','Choose descendant depth automatically',()=>{
    state.auto=!state.auto;
    if(state.auto)state.down=automaticDepth(id,children);
    change(key);
   });
   sync.push(()=>auto.setAttribute('aria-pressed',String(state.auto)));
  }
 }
 const sibs=button(bar,'Siblings','Show siblings',()=>{state.siblings=!state.siblings;change();});
 sibs.disabled=!siblings.length;
 sync.push(()=>sibs.setAttribute('aria-pressed',String(state.siblings&&siblings.length>0)));
 const direction=group('Tree direction');
 for(const horizontal of [false,true]){
  const b=button(direction,horizontal?'Horizontal':'Vertical',null,()=>{
   state.horizontal=horizontal;
   try{localStorage.setItem(preference,horizontal?'h':'v');}catch(_){}
   change();
  });
  sync.push(()=>b.setAttribute('aria-pressed',String(state.horizontal===horizontal)));
 }
 for(const update of sync)update();
 const expand=button(bar,'',null,()=>{state.limit=state.limit===60?240:60;change();});
 const showLimit=over=>{
  expand.hidden=!over&&state.limit===60;
  expand.textContent=state.limit===60?'Show up to 240 people':'Return to 60 people';
 };
 return {bar,state,address,showLimit};
}

// Hourglass: ancestors above the focus person, descendants below, one row per generation; a person's card opens or folds their line.
function hourglassTree(output,root,refocus){
 const id=root.value||people[0]?.id;if(!personBy.has(id)){output.append(empty('No public people available to draw.'));return NO_VIEW;}
 const {parents,children,partners}=kin(),MAX=12,W=184,H=60,GAP=16;
 const open={up:new Set(),down:new Set()},shut={up:new Set(),down:new Set()};
 const host=el('div'),status=el('p','','sr-only');
 status.setAttribute('role','status');
 const siblings=treeSiblings(id,parents,children,partners);
 const {bar,state,address,showLimit}=hourglassControls(id,MAX,siblings,children,side=>{
  if(side){open[side].clear();shut[side].clear();}
  build();
 });
 const locate=el('button','Centre on focus person');
 locate.type='button';bar.append(locate);
 output.append(bar,host,status);
 let pz=NO_VIEW;
 function build(keep){
  const CAP=state.limit,horizontal=state.horizontal,cross=horizontal?H:W,step=horizontal?W+56:H+44;
  const focus={id,gen:0,side:'focus',up:[],down:[],partners:[],capped:0},seen=new Map([[id,focus]]),edges=[];
  let over=0;
  const want=(n,key)=>n.gen<MAX&&(open[key].has(n.id)||!candidate(n.r)&&n.gen<state[key]&&!shut[key].has(n.id));
  const take=(owner,rows,side,list)=>{for(const {id:pid,r} of rows){if(seen.has(pid)){edges.push({side,a:owner,b:seen.get(pid),r});continue;}if(seen.size>=CAP){owner.capped++;over++;continue;}const m={id:pid,gen:owner.gen+(side==='partner'?0:1),side,up:[],down:[],partners:[],capped:0,r,from:owner};seen.set(pid,m);list.push(m);edges.push({side,a:owner,b:m,r});}};
  take(focus,partners.get(id)||[],'partner',focus.partners);
  // Draw closer generations first and reserve any remaining space for other parents.
  let up=[focus],down=[focus];
  for(let g=0;g<MAX&&(up.length||down.length);g++){const nu=[],nd=[];
   for(const n of up){n.above=(parents.get(n.id)||[]).length;if(n.above&&want(n,'up')){n.openUp=true;take(n,parents.get(n.id),'up',n.up);nu.push(...n.up);}}
   for(const n of down){n.below=(children.get(n.id)||[]).length;if(n.below&&want(n,'down')){n.openDown=true;take(n,children.get(n.id),'down',n.down);for(const c of n.down)take(c,partners.get(c.id)||[],'partner',c.partners);nd.push(...n.down);}}
   if(g===0&&state.siblings){
    for(const peer of siblings){
     if(seen.has(peer.id))continue;
     if(seen.size>=CAP){over++;continue;}
     const sibling={...peer,gen:0,side:'sibling',from:focus};
     seen.set(peer.id,sibling);
     const shared=peer.via.filter(v=>seen.has(v.parent));
     for(const v of shared)edges.push({side:'up',a:sibling,b:seen.get(v.parent),r:v.r});
     if(!shared.length)edges.push({side:'sibling',a:focus,b:sibling,r:peer.r});
    }
   }
   up=nu;down=nd;}
  for(const n of down)n.below=(children.get(n.id)||[]).length;for(const n of up)n.above=(parents.get(n.id)||[]).length;
  // Two links to a child are not evidence of a partnership. Connect each
  // other parent directly to the child, even when a partner is already shown.
  const omitted=new Set();
  for(const child of seen.values()){
   if(child.side!=='down'||candidate(child.r))continue;
   const owner=child.from;
   for(const {id:pid,r} of parents.get(child.id)||[]){
    if(pid===owner.id||candidate(r))continue;
    let peer=seen.get(pid);
    if(!peer){
     if(seen.size>=CAP){omitted.add(pid);continue;}
     peer={id:pid,gen:owner.gen,side:'coparent',via:[]};
     seen.set(pid,peer);owner.partners.push(peer);
    }
    if(peer.gen!==owner.gen||!['partner','coparent'].includes(peer.side))continue;
    if(peer.side==='coparent')peer.via.push({child,r});
    edges.push({side:'down',a:peer,b:child,r});
   }
  }
  over+=omitted.size;
  showLimit(over);
  // Tidy layout: each line is as wide as its widest generation and a card sits centred over the cards it leads to.
  const measure=(n,key,u)=>{const inner=n[key].reduce((s,k)=>s+measure(k,key,u),0)+GAP*Math.max(0,n[key].length-1);return n['w'+key]=Math.max(u(n),inner);};
  const place=(n,key,u,x0,pos)=>{const inner=n[key].reduce((s,k)=>s+k['w'+key],0)+GAP*Math.max(0,n[key].length-1);pos.set(n,x0+(n['w'+key]-u(n))/2);let x=x0+(n['w'+key]-inner)/2;for(const k of n[key]){place(k,key,u,x,pos);x+=k['w'+key]+GAP;}};
  // Lay out the two halves on a common cross-axis. Only generation
  // spacing and attachment points change when the direction is switched.
  const unit=n=>cross+n.partners.length*(cross+GAP),card=()=>cross,downPos=new Map,upPos=new Map;
  measure(focus,'down',unit);measure(focus,'up',card);
  place(focus,'down',unit,0,downPos);place(focus,'up',card,0,upPos);
  const shift=downPos.get(focus)-upPos.get(focus),all=[...seen.values()];
  const maxUp=Math.max(0,...all.filter(n=>n.side==='up').map(n=>n.gen));
  const maxDown=Math.max(0,...all.filter(n=>n.side==='down').map(n=>n.gen));
  upPos.forEach((x,n)=>{if(n!==focus)n.offset=x+shift;});
  downPos.forEach((x,n)=>{n.offset=x;n.partners.forEach((s,i)=>s.offset=x+(i+1)*(cross+GAP));});
  let older=focus.offset,younger=focus.offset+focus.partners.length*(cross+GAP);
  const peers=all.filter(n=>n.side==='sibling');
  for(const n of peers.filter(n=>byBirth(n.id,id)<0).reverse())n.offset=older-=cross+GAP;
  for(const n of peers.filter(n=>byBirth(n.id,id)>=0))n.offset=younger+=cross+GAP;
  const start=Math.min(...all.map(n=>n.offset));
  for(const n of all){
   const across=n.offset-start+20;
   const depth=(maxUp+(n.side==='up'?-n.gen:n.gen))*step+24;
   n.x=horizontal?depth:across;n.y=horizontal?across:depth;
  }
  const width=Math.max(...all.map(n=>n.x))+W+24,height=Math.max(270,Math.max(...all.map(n=>n.y))+H+24);
  const count=side=>all.filter(n=>n.side===side).length;
  const plural=(n,one,many)=>`${n} ${n===1?one:many}`;
  const label=`Hourglass tree for ${name(personBy.get(id))}: ${plural(count('up'),'ancestor','ancestors')} in ${plural(maxUp,'generation','generations')} ${horizontal?'to the left':'above'}, ${plural(count('down'),'descendant','descendants')} in ${plural(maxDown,'generation','generations')} ${horizontal?'to the right':'below'}, ${plural(count('partner'),'spouse or partner','spouses or partners')} beside.`+(peers.length?' '+plural(peers.length,'sibling','siblings')+'.':'')+
   (count('coparent')?' '+plural(count('coparent'),'other parent','other parents')+'.':'');
  const viewport=el('div',undefined,'tree-viewport hourglass-viewport'),svg=svgEl('svg',{viewBox:`0 0 ${width} ${height}`,role:'group','aria-label':label}),group=svgEl('g');
  svg.dataset.hourglass=horizontal?'horizontal':'vertical';
  svg.append(group);
  for(const {side,a,b,r} of edges){
   const cls='tree-edge'+(r&&!firm(r)?' uncertain':'');
   if(side==='partner'){
    const [l,rr]=a.offset<b.offset?[a,b]:[b,a];
    const d=horizontal?`M${l.x+W/2},${l.y+H} V${rr.y}`:`M${l.x+W},${l.y+H/2} H${rr.x}`;
    group.append(svgEl('path',{d,class:cls+' partner'}));continue;
   }
   if(side==='sibling'){
    const d=horizontal?`M${a.x},${a.y+H/2} h-13 V${b.y+H/2} H${b.x}`:`M${a.x+W/2},${a.y} v-13 H${b.x+W/2} V${b.y}`;
    group.append(svgEl('path',{d,class:cls+' sibling'}));continue;
   }
   const [parent,child]=side==='up'?[b,a]:[a,b];
   const px=parent.x+(horizontal?W:W/2),py=parent.y+(horizontal?H/2:H);
   const cx=child.x+(horizontal?0:W/2),cy=child.y+(horizontal?H/2:0);
   const d=horizontal?`M${px},${py} H${(px+cx)/2} V${cy} H${cx}`:`M${px},${py} V${(py+cy)/2} H${cx} V${cy}`;
   group.append(svgEl('path',{d,class:cls+(candidate(r)?' candidate':'')}));
  }
  const otherParents=n=>n.via.map(({child,r})=>`parent of ${name(personBy.get(child.id))} (${relLabel(r)})`).join(', ');
  let retained;
  for(const n of all){
   const p=personBy.get(n.id),side=n.side==='focus'?null:n.side;
   const relation=side==='coparent'?otherParents(n):side==='sibling'?'sibling':side==='partner'?`spouse or partner of ${name(personBy.get(n.from.id))}`:side?singular(generationName(n.gen,side==='up')):'focus person';
   const cand=candidate(n.r),open_=side==='up'?n.openUp:n.openDown,hidden=side==='up'?n.above:side==='down'?n.below:0,canToggle=(side==='up'||side==='down')&&hidden>0&&(open_||n.gen<MAX);
   const extra=side==='coparent'?'Other parent':side==='sibling'?(n.r?'Sibling':'Shared parent'):n.capped?`${n.capped} more not drawn`:cand?(side==='up'?'Candidate parent':'Candidate child'):side&&side!=='partner'&&hidden&&!open_?`${hidden} ${side==='up'?(hidden===1?'parent':'parents'):(hidden===1?'child':'children')} ${canToggle?'folded':'beyond this view'}`:side&&n.r&&!firm(n.r)?relLabel(n.r):'';
   const g=svgEl(!side&&links[id]?'a':'g',{class:`tree-node hourglass-node ${side?'':'focus'} ${cand?'candidate':''} ${n.r&&!firm(n.r)?'uncertain':''}`,transform:`translate(${n.x} ${n.y})`});g.dataset.person=n.id;
   g.append(svgEl('rect',{width:W,height:H,rx:6}));const t=svgEl('text',{x:12,y:20});t.textContent=shorten(name(p),26);const m=svgEl('text',{x:12,y:36,class:'node-meta'});m.textContent=lifespan(p)||'Dates not recorded';g.append(t,m);if(extra){const x=svgEl('text',{x:12,y:51,class:'node-meta node-extra'});x.textContent=extra;g.append(x);}
   const assessed=n.r?` (${relLabel(n.r)}${cand?(side==='up'?', candidate parent':', candidate child'):''})`:'',who=`${name(p)}, ${relation}${assessed}, ${lifespan(p)||'dates not recorded'}`;
   if(!side){if(links[id]){g.setAttribute('href',links[id]);g.setAttribute('aria-label',`${who}. Open the dossier`);}else{g.setAttribute('role','img');g.setAttribute('aria-label',who);}}
   else{g.setAttribute('tabindex',0);g.setAttribute('role','button');
    if(canToggle){const noun=side==='up'?(hidden===1?'parent':'parents'):(hidden===1?'child':'children');g.setAttribute('aria-expanded',String(!!open_));g.setAttribute('aria-label',`${who}. ${open_?'Fold':'Show'} ${hidden} ${noun}`);const badge=svgEl('g',{class:'hourglass-toggle','aria-hidden':'true',transform:horizontal?`translate(${side==='up'?0:W} ${H/2})`:`translate(${W/2} ${side==='up'?0:H})`});badge.append(svgEl('circle',{r:8}));const s=svgEl('text',{y:4,'text-anchor':'middle'});s.textContent=open_?'−':'+';badge.append(s);g.append(badge);
     activate(g,()=>{if(open_){shut[side].add(n.id);open[side].delete(n.id);}else{open[side].add(n.id);shut[side].delete(n.id);}build(n.id);status.textContent=`${open_?'Folded':'Showing'} the ${noun} of ${name(p)}.`;});}
    else{g.setAttribute('aria-label',`${who}. Centre the tree here`);activate(g,()=>refocus(n.id));}}
   if(n.id===keep)retained=g;
   group.append(g);}
  viewport.append(svg);
  const note=el('p',`Showing ${all.length} people. Select a card to show or fold that line, up to ${MAX} generations each way; a card with nothing to open centres the tree on that person. Dashed lines and outlines mark uncertain or candidate parents. Recorded connections are not proof.`+(over?` ${over} more not drawn (${CAP}-person limit); centre on a relative to see them.`:''),'hint');
  const groups=[[generationName(0,true),[{id,note:lifespan(personBy.get(id))}]]];
  const row=n=>({id:n.id,note:[n.side==='partner'?`spouse or partner of ${name(personBy.get(n.from.id))}`:`${n.side==='up'?'parent':'child'} of ${name(personBy.get(n.from.id))}`,n.r?relLabel(n.r):'',candidate(n.r)?(n.side==='up'?'candidate parent':'candidate child'):'',lifespan(personBy.get(n.id))].filter(Boolean).join(' · ')});
  for(let g=1;g<=maxUp;g++)groups.push([generationName(g,true),all.filter(n=>n.side==='up'&&n.gen===g).map(row)]);
  groups.push(['Siblings',peers.map(n=>({id:n.id,note:[n.r?relLabel(n.r):'Shared parent',lifespan(personBy.get(n.id))].filter(Boolean).join(' · ')}))]);
  groups.push(['Spouses and partners',all.filter(n=>n.side==='partner').map(row)]);
  groups.push(['Other parents',all.filter(n=>n.side==='coparent').map(n=>({id:n.id,note:otherParents(n)}))]);
  for(let g=1;g<=maxDown;g++)groups.push([generationName(g,false),all.filter(n=>n.side==='down'&&n.gen===g).map(row)]);
  const text=viewText('Text version of this hourglass tree',groups,refocus),wasOpen=host.querySelector('details')?.open;text.open=!!wasOpen;
  host.replaceChildren(viewport,note,text);pz=svgPanZoom(svg,group,width,height);
  locate.onclick=()=>{
   pz.centre(focus.x+W/2,focus.y+H/2);
   status.textContent='Centred on '+name(personBy.get(id))+'. Choose Fit tree to show the whole chart.';
  };
  retained?.focus();
 }
 build();return {address,zoom:f=>pz.zoom(f),fit:()=>pz.fit(),dispose(){pz.dispose();}};
}

// Family sun: the focus person's descendants as rings, one per generation; a slice's angle is its share of the descendants.
function familySun(output,root,refocus){
 const id=root.value||people[0]?.id;if(!personBy.has(id)){output.append(empty('No public people available to draw.'));return NO_VIEW;}
 const {children}=kin(),R0=66,T=58,MAXG=12,LINES=6,seen=new Set,rings=[];let maxGen=0;
 // A person reached by a second line is drawn again as an outline and not followed further.
 const make=(pid,gen,from,r)=>{const again=seen.has(pid);seen.add(pid);const n={id:pid,gen,kids:[],size:1,again,from,r};maxGen=Math.max(maxGen,gen);if(!again&&gen<MAXG)for(const c of children.get(pid)||[]){const k=make(c.id,gen+1,n,c.r);n.kids.push(k);n.size+=k.size;}return n;};
 const sun=make(id,0,null),focusName=name(personBy.get(id));
 if(!sun.kids.length){output.append(empty(`No descendants of ${focusName} are recorded. Choose someone with recorded children to draw a family sun.`));return NO_VIEW;}
 const lay=(n,a0,a1,line)=>{n.a0=a0;n.a1=a1;n.line=line;(rings[n.gen]||(rings[n.gen]=[])).push(n);let a=a0;for(const [i,c] of n.kids.entries()){const w=(a1-a0)*c.size/(n.size-1);lay(c,a,a+w,n.gen?line:i%LINES);a+=w;}};lay(sun,-Math.PI/2,Math.PI*1.5,null);
 const S=R0+maxGen*T+12,viewport=el('div',undefined,'tree-viewport sun-viewport'),unique=seen.size-1;
 const svg=svgEl('svg',{viewBox:`0 0 ${2*S} ${2*S}`,role:'group','aria-label':`Family sun for ${focusName}: ${unique} recorded descendants in ${maxGen} generations. Each ring is a generation; a slice's width is its share of the descendants. Select a slice to centre the sun on that person.`}),pan=svgEl('g'),group=svgEl('g',{transform:`translate(${S} ${S})`});svg.dataset.sun='';pan.append(group);svg.append(pan);
 const readout=el('p','Hover over or focus a slice to see who it is.','sun-readout');readout.setAttribute('aria-live','polite');
 const pt=(r,a)=>`${(r*Math.cos(a)).toFixed(2)},${(r*Math.sin(a)).toFixed(2)}`;
 const arc=(r0,r1,a0,a1)=>{if(a1-a0>Math.PI*2-1e-6)return `M${r1},0A${r1},${r1} 0 1 1 ${-r1},0A${r1},${r1} 0 1 1 ${r1},0ZM${r0},0A${r0},${r0} 0 1 0 ${-r0},0A${r0},${r0} 0 1 0 ${r0},0Z`;const large=a1-a0>Math.PI?1:0;return `M${pt(r1,a0)}A${r1},${r1} 0 ${large} 1 ${pt(r1,a1)}L${pt(r0,a1)}A${r0},${r0} 0 ${large} 0 ${pt(r0,a0)}Z`;};
 const describe=n=>{const p=personBy.get(n.id);return `${name(p)}${lifespan(p)?` (${lifespan(p)})`:''}, generation ${n.gen}, ${singular(generationName(n.gen,false))} of ${name(personBy.get(n.from.id))}${firm(n.r)?'':` (${relLabel(n.r)})`}, ${n.again?'also descends through another line':`${n.size-1} descendant${n.size===2?'':'s'}`}`;};
 const centre=svgEl('circle',{r:R0-4,class:'sun-centre'});group.append(centre);
 const words=focusName.split(' '),half=Math.ceil(words.length/2);[words.slice(0,half).join(' '),words.slice(half).join(' ')].filter(Boolean).forEach((line,i,all)=>{const t=svgEl('text',{y:(i-(all.length-1)/2)*14+4,'text-anchor':'middle',class:'sun-centre-label','aria-hidden':'true'});t.textContent=shorten(line,14);group.append(t);});
 for(let g=1;g<=maxGen;g++)for(const n of rings[g]||[]){const r0=R0+(g-1)*T,r1=R0+g*T,s=svgEl('path',{d:arc(r0,r1,n.a0,n.a1),'fill-rule':'evenodd',class:`sun-slice sun-line-${n.line} ${n.again?'again':''} ${firm(n.r)?'':'uncertain'}`,tabindex:0,role:'button','aria-label':`${describe(n)}. Centre the sun here`,'fill-opacity':Math.max(.5,1-(g-1)*.1).toFixed(2)});s.dataset.person=n.id;s.dataset.generation=g;
  const show=()=>{readout.textContent=describe(n);};s.addEventListener('pointerenter',show);s.addEventListener('focus',show);activate(s,()=>refocus(n.id));group.append(s);
  // Names that fit run along a wide slice, or out along the radius of a narrow one.
  const mid=(n.a0+n.a1)/2,rm=r0+T/2,length=(n.a1-n.a0)*rm,deg=mid*180/Math.PI;let text=null,rot=0;
  if(length>=64){text=shorten(name(personBy.get(n.id)),Math.floor((length-8)/6.4));rot=deg+90+(Math.sin(mid)>0?180:0);}else if(length>=13){text=shorten(name(personBy.get(n.id)).split(' ')[0],8);rot=deg+(Math.cos(mid)<0?180:0);}
  if(text){const t=svgEl('text',{transform:`translate(${pt(rm,mid)}) rotate(${rot.toFixed(1)})`,'text-anchor':'middle',y:4,class:'sun-label','aria-hidden':'true'});t.textContent=text;group.append(t);}}
 viewport.append(svg);
 const legend=el('div',undefined,'sun-legend'),lines=el('ul'),gens=el('ul');for(const [heading,items] of [['Lines from each child',lines],['Generations',gens]]){const part=el('div');part.append(el('p',heading,'meta'),items);legend.append(part);}
 sun.kids.forEach((c,i)=>{const li=el('li'),sw=el('span',undefined,`sun-swatch sun-line-${i%LINES}`);sw.setAttribute('aria-hidden','true');li.append(sw,`${name(personBy.get(c.id))}: ${c.size-1} descendant${c.size===2?'':'s'}`);lines.append(li);});
 const firstSeen=g=>(rings[g]||[]).filter(n=>!n.again);
 for(let g=1;g<=maxGen;g++){const again=(rings[g]||[]).length-firstSeen(g).length;gens.append(el('li',`Generation ${g} · ${generationName(g,false).toLowerCase()}: ${firstSeen(g).length}${again?` (and ${again} reached again through another line)`:''}`));}
 const note=el('p',`${unique} recorded descendants of ${focusName}. Select a slice, or a person in the text version, to centre the sun on them.${maxGen>=MAXG?` Generations past ${MAXG} are not drawn.`:''} Recorded connections are not proof.`,'hint');
 const text=viewText('Text version of this family sun',Array.from({length:maxGen},(_,i)=>[`Generation ${i+1} · ${generationName(i+1,false)} (${firstSeen(i+1).length})`,(rings[i+1]||[]).map(n=>({id:n.id,note:[`${n.gen===1?'child':'descendant'} of ${name(personBy.get(n.from.id))}`,firm(n.r)?'':relLabel(n.r),n.again?'also descends through another line':`${n.size-1} descendant${n.size===2?'':'s'}`,lifespan(personBy.get(n.id))].filter(Boolean).join(' · ')}))]),refocus);
 output.append(viewport,readout,legend,note,text);const pz=svgPanZoom(svg,pan,2*S,2*S);return {zoom:pz.zoom,fit:pz.fit,dispose(){}};
}

// Lanes: the focus person's parents' family, their own family and each child's family, as lifespan bars on one time axis.
function familyLanes(output,root,refocus){
 const id=root.value||people[0]?.id;if(!personBy.has(id)){output.append(empty('No public people available to draw.'));return NO_VIEW;}
 const {parents,children,partners}=kin(),ids=(m,pid)=>(m.get(pid)||[]).map(x=>x.id),who=pid=>name(personBy.get(pid)),lanes=[];
 const parentIds=ids(parents,id),siblings=new Set(parentIds.flatMap(p=>ids(children,p)));
 for(const r of relationsByPerson.get(id)||[])if(SIBLING_KINDS.includes(r.kind)&&inPublicTree(r)){const o=r.subject_id===id?r.object_id:r.subject_id;if(personBy.has(o)&&o!==id)siblings.add(o);}
 if(parentIds.length||siblings.size){siblings.add(id);lanes.push({title:`Parents' family${parentIds.length?`: ${parentIds.map(who).join(' & ')}`:''}`,rows:[...parentIds.map(p=>[p,'parent']),...[...siblings].sort(byBirth).map(s=>[s,s===id?'focus person':'sibling'])]});}
 const family=(pid,role,title)=>({title,rows:[[pid,role],...ids(partners,pid).map(s=>[s,'spouse or partner']),...ids(children,pid).map(c=>[c,role==='focus person'?'child':'grandchild'])]});
 lanes.push(family(id,'focus person',`Own family: ${who(id)}`));
 for(const c of ids(children,id))if(ids(partners,c).length||ids(children,c).length)lanes.push(family(c,'child',`Family of ${who(c)}`));
 // A bar runs from birth to death; without them, from the first to the last dated event.
 const span=pid=>{const ev=pe(personBy.get(pid)).filter(e=>year(e.date)!==null).sort(byDate),ys=ev.map(e=>year(e.date)),b=vitalRecord(personBy.get(pid),'birth',ev),d=vitalRecord(personBy.get(pid),'death',ev);return {ev,start:b?year(b.date):ys[0]??null,end:d?year(d.date):ys[ys.length-1]??null,closed:!!d};};
 const spans=new Map;lanes.forEach(l=>l.rows.forEach(([pid])=>{if(!spans.has(pid))spans.set(pid,span(pid));}));
 const known=[...spans.values()].filter(s=>s.start!==null),lo=known.length?Math.min(...known.map(s=>s.start)):0,hi=known.length?Math.max(...known.map(s=>s.end)):0;
 const step=hi-lo>200?50:hi-lo>80?20:hi-lo>30?10:5,from=Math.floor(lo/step)*step,to=Math.max(from+step,Math.ceil(hi/step)*step),W=900,X0=214,X1=W-24,ROW=24,HEAD=30,AXIS=34;
 const x=y=>X0+(y-from)/(to-from)*(X1-X0),height=AXIS+lanes.reduce((s,l)=>s+HEAD+l.rows.length*ROW+8,0)+10;
 const viewport=el('div',undefined,'tree-viewport lanes-viewport'),bars=lanes.reduce((s,l)=>s+l.rows.filter(([pid])=>spans.get(pid).start!==null).length,0);
 const svg=svgEl('svg',{viewBox:`0 0 ${W} ${height}`,role:'group','aria-label':`Family lanes around ${who(id)}: ${lanes.length} famil${lanes.length===1?'y':'ies'}, ${bars} lifespan bars${known.length?` from ${lo} to ${hi}`:''}.`}),group=svgEl('g');svg.dataset.lanes='';svg.append(group);
 if(known.length)for(let y=from;y<=to;y+=step){group.append(svgEl('line',{x1:x(y),x2:x(y),y1:AXIS-6,y2:height-10,class:'lane-grid'}));const t=svgEl('text',{x:x(y),y:AXIS-12,'text-anchor':'middle',class:'lane-year'});t.textContent=y;group.append(t);}
 let top=AXIS;
 for(const lane of lanes){const head=svgEl('text',{x:8,y:top+20,class:'lane-head'});head.textContent=shorten(lane.title,110);group.append(head);top+=HEAD;
  for(const [pid,role] of lane.rows){const p=personBy.get(pid),s=spans.get(pid),cy=top+ROW/2,row=svgEl('g',{class:`lane-row ${pid===id?'focus':''}`});
   const nameNode=svgEl(links[pid]?'a':'g',{});if(links[pid])nameNode.setAttribute('href',links[pid]);nameNode.setAttribute('aria-label',`${name(p)}, ${role}, ${lifespan(p)||'no dated events'}`);if(!links[pid])nameNode.setAttribute('role','img');
   const t=svgEl('text',{x:18,y:cy+4,class:'lane-name'});t.textContent=shorten(name(p),27);nameNode.append(t);row.append(nameNode);
   if(s.start===null){const n=svgEl('text',{x:X0,y:cy+4,class:'lane-year','aria-hidden':'true'});n.textContent='No dated events';row.append(n);}
   else{row.append(svgEl('rect',{x:x(s.start),y:cy-5,width:Math.max(4,x(s.end)-x(s.start)),height:10,rx:5,class:`lane-bar ${pid===id?'focus':''} ${s.closed?'':'open'}`}));
    for(const e of s.ev){const c=svgEl('circle',{cx:x(year(e.date)),cy,r:3,class:'lane-event'});const title=svgEl('title');title.textContent=`${name(p)}: ${e.kind} ${eventDate(e)}`;c.append(title);row.append(c);}}
   group.append(row);top+=ROW;}
  top+=8;}
 viewport.append(svg);
 const undated=new Map;spans.forEach((_,pid)=>pe(personBy.get(pid)).filter(e=>year(e.date)===null).forEach(e=>undated.set(e.id+'\u0000'+pid,[pid,e])));
 const extra=el('div',undefined,'lanes-undated');extra.append(el('h2','Events without a year'));if(undated.size){const ul=el('ul');for(const [pid,e] of [...undated.values()].sort((a,b)=>byBirth(a[0],b[0])||a[1].id.localeCompare(b[1].id))){const li=el('li');li.append(personLink(personBy.get(pid)),` · ${e.kind}${e.date?` (${eventDate(e)})`:' (date not recorded)'}`);ul.append(li);}extra.append(ul);}else extra.append(el('p','Every recorded event of these people has a year.','meta'));
 const note=el('p',`${lanes.length} famil${lanes.length===1?'y':'ies'}, ${bars} lifespan bars on one time axis. A bar runs from a recorded birth to a recorded death; a faded bar runs between the first and last dated events instead. Dots mark dated events.`,'hint');
 const text=viewText('Text version of these lanes',lanes.map(l=>[l.title,l.rows.map(([pid,role])=>({id:pid,note:[role,lifespan(personBy.get(pid))||'no dated events'].join(' · ')}))]),refocus);
 output.append(viewport,note,extra,text);const pz=svgPanZoom(svg,group,W,height);return {zoom:pz.zoom,fit:pz.fit,dispose(){}};
}
const TREE_VIEWS={hourglass:hourglassTree,sun:familySun,lanes:familyLanes};
// A view in its own module (reading_room.js, the Branch cards view) registers a maker before this script runs; it is
// handed the shared data and helpers, and an assessment read as a badge reads it: a grade counts as its confidence.
const assess=r=>{const c=String(r?.confidence||'unknown'),g=GRADES[r?.grade],level=(g&&data.site?.grade_confidence?.[r.grade])||c;return {level,family:FAMILY[level]||'unassessed',words:(g||CONFIDENCE[c]||'Unassessed')+(Number.isInteger(r?.estimate)?` · ${r.estimate}%`:'')};};
for(const [key,make] of Object.entries(window.GENEALOGY_TREE_VIEWS||{})){try{TREE_VIEWS[key]=make({people,personBy,placeBy,relationships,links,atlas:data.site?.atlas,portable,regionOfPlace,el,svgEl,name,lifespan,pe,preferredEvents,vitalRecord,year,assess,empty,PARENT_KINDS,PARTNER_KINDS,SIBLING_KINDS});}catch(error){console.warn('Optional genealogy enhancement unavailable:',key,error);}}
// The atlas lives in atlas.js, loaded on the tree page only; it draws with these helpers.
let openTreeView=null;
// One helper object for the atlas and the tree page's person drawer, both drawn by atlas.js.
let atlasH=null;
const atlasHelpers=()=>{if(atlasH)return atlasH;const studyUrls=data.site?.study_urls||{};
 return atlasH={portable,data,people,personBy,placeBy,kin,name,selectPerson,personId,personIdentifiers,lifespan,shownDates,pe,preferredEvents,vitalRecord,eventPlace,eventDate,regionOfPlace,links,el,empty,relBadges,firm,canonical,surnameOf,fold,FAMILY,GRADES,plural,year:vitalYear,byDate,prefix:root,
  studies:list('studies'),claimsOf:id=>claimsByPerson.get(id)||[],studyUrl:id=>root+(studyUrls[id]||`studies/s-${sha256(id)}.html`),open:(value,id)=>openTreeView?.(value,id)};};
TREE_VIEWS.atlas=(output,menu)=>{if(typeof window.GenealogyAtlas!=='function'){output.append(empty('The atlas could not be loaded. Choose another view.'));return NO_VIEW;}
 return window.GenealogyAtlas(output,menu,atlasHelpers());};
// The dossier anchors each relationship as "r-" + the SHA-256 of its id (site.py's _anchor), so a step can link to its entry.
function sha256(text){
 const K=[],H=[],prime=n=>{for(let d=2;d*d<=n;d++)if(n%d===0)return false;return true;};
 for(let n=2;K.length<64;n++)if(prime(n)){if(H.length<8)H.push(Math.pow(n,1/2)*2**32|0);K.push(Math.pow(n,1/3)*2**32|0);}
 const bytes=new TextEncoder().encode(text),len=bytes.length,total=(len+72)>>6<<6,m=new Uint8Array(total),v=new DataView(m.buffer),w=new Int32Array(64),ror=(x,n)=>x>>>n|x<<32-n;
 m.set(bytes);m[len]=0x80;v.setUint32(total-8,Math.floor(len/2**29));v.setUint32(total-4,len*8>>>0);
 for(let o=0;o<total;o+=64){
  for(let i=0;i<64;i++)w[i]=i<16?v.getInt32(o+i*4):(ror(w[i-15],7)^ror(w[i-15],18)^w[i-15]>>>3)+w[i-7]+(ror(w[i-2],17)^ror(w[i-2],19)^w[i-2]>>>10)+w[i-16]|0;
  let [a,b,c,d,e,f,g,h]=H;
  for(let i=0;i<64;i++){const t1=h+(ror(e,6)^ror(e,11)^ror(e,25))+(e&f^~e&g)+K[i]+w[i]|0,t2=(ror(a,2)^ror(a,13)^ror(a,22))+(a&b^a&c^b&c)|0;h=g;g=f;f=e;e=d+t1|0;d=c;c=b;b=a;a=t1+t2|0;}
  [a,b,c,d,e,f,g,h].forEach((x,i)=>H[i]=H[i]+x|0);}
 return H.map(x=>(x>>>0).toString(16).padStart(8,'0')).join('');
}
// A relationship reads "subject's <kind> is object" (models.Relationship); a step says it from the side it is walked.
const PARENT_WORD={father:'father',mother:'mother',adoptive_parent:'adoptive parent',biological_parent:'biological parent'};
const SAME_WORD={spouse:'spouse',partner:'partner',husband:'spouse',wife:'spouse',marriage:'spouse',sibling:'sibling',brother:'sibling',sister:'sibling',half_sibling:'half-sibling','half-sibling':'half-sibling'};
// Each step: the words between the two people, and whether it goes up to a parent (1) or down to a child (-1).
function stepWords(r,from){const k=String(r?.kind||'').toLowerCase(),word=k.replace(/_/g,' ')||'relative',own=r?.subject_id===from,role=r?.pedigree&&r.pedigree!=='birth'?` (${r.pedigree})`:'';
 if(PARENT_KINDS.includes(k))return own?{words:` is the child${role} of `,dir:1}:{words:` is the ${PARENT_WORD[k]||'parent'}${role} of `,dir:-1};
 if(k==='child')return own?{words:` is the parent${role} of `,dir:-1}:{words:` is the child${role} of `,dir:1};
 if(k in SAME_WORD)return {words:` is the ${own||!['husband','wife','brother','sister'].includes(k)?SAME_WORD[k]:k} of `,dir:0};
 return own?{words:`’s ${word} is `,dir:0}:{words:` is the ${word} of `,dir:0};}
const kinName=(n,up)=>n<2?(up?'child':'parent'):n===2?(up?'grandchild':'grandparent'):`${n>3?ordinal(n-2)+' ':''}great-grand${up?'child':'parent'}`;
// Possible links and links the source tree marks as doubtful wait for "Include uncertain relationships" (site.py's uncertain_link).
const uncertainLink=r=>effectiveConfidence(r)==='possible'||/uncertain|challenged|disputed|proposed|doubt/i.test(r?.tree_status||'');
const compareIndex=window.GENEALOGY_COMPARE;
const linkEvidence=r=>compareIndex?.links[r.id]?.url?root+compareIndex.links[r.id].url:
 links[r.subject_id]?`${links[r.subject_id].split('#')[0]}#r-${sha256(r.id)}`:null;
function connectionReading(relation){
 const detail=compareIndex?.links[relation.id];
 if(!detail||(!detail.reason&&!detail.evidence?.length&&!detail.citations?.length))return null;
 const details=el('details',undefined,'connection-reading');
 details.append(el('summary','Read the evidence'));
 if(detail.reason)details.append(el('p',detail.reason));
 const readings=new Set();
 const source=cid=>{
  const entry=compareIndex.citations[cid];
  if(!entry)return;
  const a=el('a',entry[0]);a.href=root+entry[1];
  const line=el('p');line.append(a);details.append(line);
 };
 for(const key of detail.evidence||[]){
  const assessment=compareIndex.assessments[key];
  source(assessment.citation);readings.add(assessment.citation);
  const stance=el('strong',assessment.supports?'Supports':'Challenges');
  details.append(sentence([stance,' · ',assessment.assessment]));
  if(assessment.limitation)details.append(el('p','Limitation · '+assessment.limitation,'note'));
 }
 for(const cid of detail.citations||[])if(!readings.has(cid))source(cid);
 return details;
}
function pairTools(out,first,second,path){
 const bar=el('div',undefined,'reader-links pair-tools');
 const copy=el('button','Copy link'),file=el('button',path?'Download path':'Download comparison');
 const status=el('span');status.setAttribute('role','status');
 copy.onclick=async()=>{
  try{await navigator.clipboard.writeText(location.href);status.textContent='Link copied.';}
  catch(_){const input=el('input');input.value=location.href;input.readOnly=true;status.replaceChildren(field('Copy this address',input));input.select();}
 };
 const describe=p=>({
  id:p.id,name:name(p),url:links[p.id],
  ...compareIndex?.individuals[p.id],studies:p.study_ids||[],
  network:compareIndex?.profiles?links[p.id].replace(/\.html$/,'.network.json'):undefined
 });
 file.onclick=()=>window.GenealogyReader.download(path?'relationship-path.json':'comparison.json',JSON.stringify({
  people:[describe(first),describe(second)],
  steps:path?.map(st=>({from:st.from,to:st.to,relationship:st.relation.id,assessment:relLabel(st.relation),
   url:linkEvidence(st.relation),wording:st.words.trim()}))
 },null,2));
 const pair=new URLSearchParams({a:first.id,b:second.id});
 if(path)bar.append(window.GenealogyReader.anchor(root+'compare.html?'+pair,'Compare people'));
 bar.append(window.GenealogyReader.anchor(root+'advanced-map.html?'+new URLSearchParams({person:first.id,compare:second.id}),'Compare places'),copy,file,status);
 out.append(bar);
}
// Both people in the address once chosen, so a result can be shared; file:// pages may refuse, and the tool still works.
function keepAddress(pairs){try{const u=new URL(location.href);for(const [k,v] of pairs){if(v)u.searchParams.set(k,v);else u.searchParams.delete(k);}if(u.href!==location.href)history.replaceState(history.state,'',u.href);}catch(_){/* keep going */}}
const sentence=(parts,cls)=>{const p=el('p',undefined,cls);parts.forEach(x=>p.append(typeof x==='string'?document.createTextNode(x):x));return p;};
function comparison(){
 const a=$('[data-compare-a]'),b=$('[data-compare-b]'),out=$('#compare-result');if(!a||!b||!out)return;fillPeople(a);fillPeople(b);preselect(a,b);
 const edition=new URLSearchParams(location.search).get('edition');
 const form=a.form,lookup=window.GenealogyReader.anchor;
 const guidance=$('.comparison-note'),extras=$('.compare-examples');
 if(edition!=='shared'&&guidance&&extras)extras.append(guidance);
 let current;
 if(edition==='advanced'){
  const notice=el('p',undefined,'comparison-edition');
  current=lookup('compare.html?edition=shared','Compare the current assessments →');
  notice.append('This view uses the published snapshot of the project. ',current);
  form.parentElement.querySelector('.eyebrow')?.before(notice);
 }
 function editionLink(which){
  const params=new URLSearchParams({edition:which});
  for(const menu of [a,b])if(menu.value)params.set(menu.name,menu.value);
  return root+'compare.html?'+params;
 }
 const recordSpan=p=>{
  const range=compareIndex?.individuals[p.id]?.record_years;
  return range?[...new Set(range)].join('–'):'No dated records';
 };
 function contrasts(pa,pb,fa,shared){
  const panel=el('section',undefined,'comparison-common');
  panel.append(el('h2','Connections and contrasts'));
  const columns=el('div',undefined,'compare-shared');
  for(const [key,title] of [['places','Shared places'],['studies','Shared research groups'],['relatives','Shared relatives']]){
   const box=el('div');
   box.append(el('h3',title));
   if(!shared[key].size)box.append(el('p','None recorded'));
   else{
    const ul=el('ul');
    for(const id of shared[key]){
     const {label,href}=fa[key].get(id);
     const li=el('li');
     li.append(href?lookup(href,label):label);
     if(key==='studies'&&compareIndex?.profiles){
      const group=lookup(root+'browse/group-'+sha256(id)+'.html','Compare the group');
      li.append(' · ',group);
     }
     ul.append(li);
    }
    box.append(ul);
   }
   columns.append(box);
  }
  const spans=el('div');
  spans.append(el('h3','Recorded date ranges'));
  for(const p of [pa,pb])spans.append(sentence([personLink(p),' · ',recordSpan(p)]));
  columns.append(spans);
  panel.append(columns);
  const actions=el('p',undefined,'reader-links');
  if(compareIndex?.profiles)for(const [p,label] of [[pa,'First'],[pb,'Second']]){
   if(links[p.id])actions.append(lookup(links[p.id].replace(/\.html$/,'.network.json'),label+' family network (JSON)'));
  }
  if(actions.childElementCount)panel.append(actions);
  return panel;
 }
 const placeLinks=Object.fromEntries(Object.entries({...data.site?.place_routes,...data.site?.place_urls}).map(([id,url])=>[id,window.GENEALOGY_SITE_DATA?root+url:url]));
 const studyNames=new Map(list('studies').map(s=>[s.id,s.title]));
 const pairEntries=(entries,label)=>new Map(entries.map(id=>[id,label(id)]));
 // Every value a row can share, keyed so the two people's sets can be intersected.
 const facts=p=>({
  studies:pairEntries((p.study_ids||[]).filter(id=>studyNames.has(id)),id=>({label:studyNames.get(id),href:root+(compareIndex?.studies[id]||`studies/s-${sha256(id)}.html`)})),
  readings:pairEntries(compareIndex?.individuals[p.id]?.citations||[],id=>({label:compareIndex.citations[id][0],href:root+compareIndex.citations[id][1]})),
  born:vitalYear(dates(p)[0]),died:vitalYear(dates(p)[1]),names:new Map((p.names||[]).map(n=>[fold(n.value),{label:n.value}])),
  surnames:new Map((p.names||[]).filter(n=>n.surname).map(n=>[fold(canonical(n.surname)),{label:n.surname}])),
  places:new Map(pe(p).filter(e=>placeBy.has(e.place_id)).map(e=>[e.place_id,{label:placeBy.get(e.place_id).name||'Unnamed place',href:placeLinks[e.place_id]}])),
  relatives:new Map((relationsByPerson.get(p.id)||[]).filter(inPublicTree).map(r=>{
   const id=r.subject_id===p.id?r.object_id:r.subject_id;
   return [id,{label:name(personBy.get(id)),href:links[id]}];
  }))});
 const pills=(items,shared,none)=>{if(!items.size)return document.createTextNode(none);const ul=el('ul',undefined,'value-pills');for(const [key,{label,href}] of items){const li=el('li',undefined,shared.has(key)?'shared':undefined),n=el(href?'a':'span',label);if(href)n.href=href;li.append(n);if(shared.has(key))li.append(el('span','both','pill-note'));ul.append(li);}return ul;};
 const dateCell=(raw,same)=>{const s=el('span',raw);if(raw!=='Unknown')s.dataset.date=raw;return same?[s,el('span',' · same year','pill-note')]:[s];};
 function draw(){
  out.replaceChildren();
  const pa=personBy.get(a.value),pb=personBy.get(b.value);
  form.classList.toggle('empty-pair',!pa&&!pb);
  keepAddress([['a',pa?.id],['b',pb?.id],['person','']]);
  if(current)current.setAttribute('href',editionLink('shared'));
  if(!pa||!pb){
   form.append(out);
   out.append(el('p',pa||pb?'Choose two people to compare the recorded details.':'Choose two people to compare.','comparison-status'));
   return;
  }
  form.after(out);
  const fa=facts(pa),fb=facts(pb),both=k=>new Set([...fa[k].keys()].filter(x=>fb[k].has(x)));
  const shared={studies:both('studies'),readings:both('readings'),names:both('names'),surnames:both('surnames'),places:both('places'),relatives:both('relatives')},born=fa.born!==null&&fa.born===fb.born,died=fa.died!==null&&fa.died===fb.died;
  const common=[born&&'birth year',died&&'death year',...[['names','name'],['surnames','surname'],['places','place'],['relatives','relative'],['studies','study'],['readings','record']].filter(([k])=>shared[k].size).map(([k,w])=>`${shared[k].size} ${w}${shared[k].size===1?'':'s'}`)].filter(Boolean);
  out.append(el('p',common.length?`In common: ${common.length>1?common.slice(0,-1).join(', ')+' and '+common.at(-1):common[0]}. Shared values are marked “both” below.`:'No recorded date, name, place or relative in common.','compare-summary'));
  const direct=pa.id===pb.id?null:(relationsByPerson.get(pa.id)||[]).find(r=>inPublicTree(r)&&(r.subject_id===pb.id||r.object_id===pb.id));
  const next=el('a','Find how they are connected →');next.href=`${root}connections.html?a=${encodeURIComponent(pa.id)}&b=${encodeURIComponent(pb.id)}`;
  out.append(direct?sentence(['Recorded link: ',name(pa),stepWords(direct,pa.id).words,name(pb),` (${relLabel(direct)}). `,next],'meta'):
   sentence([pa.id===pb.id?'Both sides show the same person. ':'No direct family link recorded. ',next],'meta'));
  const detail=direct&&connectionReading(direct);
  if(detail)out.append(detail);
  const grid=el('div',undefined,'comparison');
  for(const [p,f] of [[pa,fa],[pb,fb]]){const card=el('section',undefined,'card'),h=el('h2');h.append(personLink(p),peek('person',p.id,name(p)));card.append(h);const dl=el('dl');
   const add=(k,v,hit)=>{const dd=el('dd',undefined,hit?'shared':undefined);dd.append(...[v].flat());dl.append(el('dt',k),dd);};
   for(const [kind,title,i,match] of [['birth','Born',0,born],['death','Died',1,died]]){
    const where=pe(p).find(e=>e.kind===kind&&f.places.has(e.place_id))?.place_id;
    const value=dateCell(dates(p)[i],match);
    if(where){
     const {href,label}=f.places.get(where);
     value.push(' · ',href?lookup(href,label):label);
    }
    add(title,value,match);
   }
   add('Names',pills(f.names,shared.names,'No name recorded'));add('Surname',pills(f.surnames,shared.surnames,'No surname recorded'));
   add('Places',pills(f.places,shared.places,'No place recorded'));add('Relatives',pills(f.relatives,shared.relatives,'No public relationships recorded'));
   add('Studies',pills(f.studies,shared.studies,'No linked studies'));
   const record=compareIndex?.individuals[p.id];
   if(record?.source_quality){
    const range=record.record_years;
    const years=recordSpan(p);
    const missing=range&&record.undated_records?' · '+record.undated_records+' undated':'';
    add('Recorded date range',years+missing);
    add('Source quality',Object.entries(record.source_quality).map(([label,count])=>label+' × '+count.toLocaleString()).join(' · '));
   }
   add('Source readings',pills(f.readings,shared.readings,'No linked readings'));
   const questions=compareIndex?.individuals[p.id]?.questions||[];
   if(questions.length){
    const items=el('ul');
    for(const [label,url] of questions){
     const item=el('li');item.append(window.GenealogyReader.anchor(root+url,label));items.append(item);
    }
    add('Open questions',items);
   }else add('Open questions','None listed');
   const cs=claimsByPerson.get(p.id)||[];add('Claims',`${cs.length} recorded · ${cs.filter(c=>c.status==='supported').length} supported`);card.append(dl);grid.append(card);}
  grid.append(contrasts(pa,pb,fa,shared));
  out.append(grid,el('p','Similar details are research leads. Comparison does not establish identity or authorize a merge.','note'));
  pairTools(out,pa,pb);
  if(edition!=='advanced')out.querySelector('.pair-tools').append(lookup(editionLink('advanced'),'Open the published comparison'));
 }
 a.addEventListener('change',draw);b.addEventListener('change',draw);draw();
}
function connectionReview(out,steps,list){
 // Keep the first equally weak step. A percentage is the author's estimate,
 // so only the recorded confidence level is used to compare links.
 const rank=relation=>({documented:3,probable:2,possible:1})[effectiveConfidence(relation)]||0;
 let first=-1,lowest=3,unchecked=0;
 steps.forEach(({relation},i)=>{
  const score=rank(relation);
  if(score<3)unchecked++;
  if(score<lowest){first=i;lowest=score;}
 });
 if(first<0)return;
 const {from,to,relation}=steps[first];
 const row=list.children[first];
 const review=el('aside',undefined,'connection-review');
 const jump=el('button','Read the evidence for this step');
 jump.type='button';
 jump.onclick=()=>{
  const detail=$('.connection-reading',row);
  if(detail)detail.open=true;
  const target=detail?.querySelector('summary')||row.querySelector('a[aria-label]')||row;
  if(target===row)row.tabIndex=-1;
  target.focus({preventScroll:true});
  row.scrollIntoView({block:'center'});
 };
 review.append(sentence([el('strong','First link to check'), ' · ',personLink(personBy.get(from)),' ↔ ',
   personLink(personBy.get(to)), ' ('+relLabel(relation)+')']),jump,
   el('p',plural(unchecked,'step')+' without a documented assessment. Check the linked profiles for the full record.','meta'));
 out.append(review);
}
function connections(){
 const a=$('[data-connection-a]'),b=$('[data-connection-b]'),out=$('#connection-result');if(!a||!b||!out)return;fillPeople(a);fillPeople(b);preselect(a,b);
 const level=$('[data-connection-evidence]'),partners=$('[data-connection-partners]'),uncertain=$('[data-connection-uncertain]'),params=new URLSearchParams(location.search);
 // ?evidence= comes from the form, where an unticked box is simply absent; a dossier's ?a= link keeps the defaults.
 if(level&&params.has('evidence')){if([...level.options].some(o=>o.value===params.get('evidence')))level.value=params.get('evidence');partners.checked=params.has('partners')&&params.get('partners')!=='0';uncertain.checked=params.has('uncertain')&&params.get('uncertain')!=='0';}
 else if(level){
  if(params.get('policy')==='documented')level.value='documented';
  if(params.has('partners'))partners.checked=params.get('partners')!=='0';
  uncertain.checked=params.get('proposed')==='1';
 }
 const settings=()=>({level:level?.value||'any',partners:partners?partners.checked:true,uncertain:uncertain?uncertain.checked:true});
 const allowed=(r,s)=>effectiveConfidence(r)!=='disproved'&&(s.level==='any'||(s.level==='documented'?effectiveConfidence(r)==='documented':firm(r)))&&(s.partners||!PARTNER_KINDS.includes(String(r.kind||'').toLowerCase()))&&(s.uncertain||!uncertainLink(r));
 // Breadth-first over the links the settings allow: the fewest steps, each with the relationship that made it.
 function route(from,to,s){const adjacency=new Map;for(const r of relationships){if(!allowed(r,s)||!personBy.has(r.subject_id)||!personBy.has(r.object_id))continue;for(const [x,y] of [[r.subject_id,r.object_id],[r.object_id,r.subject_id]]){if(!adjacency.has(x))adjacency.set(x,[]);adjacency.get(x).push({id:y,relation:r});}}
  const queue=[from],seen=new Map([[from,null]]);for(let i=0;i<queue.length&&!seen.has(to);i++)for(const n of adjacency.get(queue[i])||[])if(!seen.has(n.id)){seen.set(n.id,{previous:queue[i],relation:n.relation});queue.push(n.id);}
  if(!seen.has(to))return null;const path=[];for(let id=to;seen.get(id);id=seen.get(id).previous)path.unshift({from:seen.get(id).previous,to:id,relation:seen.get(id).relation});return path;}
 function draw(){out.replaceChildren();const pa=personBy.get(a.value),pb=personBy.get(b.value);
  const s=settings(),changed=s.level!=='any'||!s.partners||s.uncertain;
  keepAddress([['a',pa?.id],['b',pb?.id],['evidence',changed?s.level:''],['partners',changed&&s.partners?'1':''],['uncertain',changed&&s.uncertain?'1':''],['policy',''],['proposed',''],['person','']]);
  if(!pa&&!pb)return;
  if(!pa||!pb){out.append(empty('Choose a second person to find the connection.'));return;}
  if(pa===pb){out.append(empty('Choose two different people.'));return;}
  const path=route(pa.id,pb.id,s);
  if(!path){const loose=route(pa.id,pb.id,{level:'any',partners:true,uncertain:true});out.append(empty(loose?`No connection with these settings. A ${loose.length}-step route exists if you lower the evidence threshold or include partnerships or uncertain relationships.`:'No connection found in the public records in this project. This does not establish that the people are unrelated.'));return;}
  const steps=path.map(st=>({...st,...stepWords(st.relation,st.from)})),line=steps.every(x=>x.dir===1)||steps.every(x=>x.dir===-1);
  // Up to parents and then down to children: the turning point is an ancestor they share.
  const turn=steps.findIndex(x=>x.dir!==1),shared=turn>0&&steps.slice(turn).every(x=>x.dir===-1)?personBy.get(steps[turn].from):null;
  out.append(line?sentence([personLink(pa),` is a ${kinName(steps.length,steps[0].dir===1)} of `,personLink(pb),'.'],'connection-summary')
   :sentence([personLink(pa),' and ',personLink(pb),` are connected in ${steps.length} step${steps.length===1?'':'s'}`,...(shared?[', through a shared ancestor, ',personLink(shared)]:[]),'.'],'connection-summary'));
  out.append(el('p',`${plural(steps.length,'recorded connection')} · shortest available path with these settings`,'result-count'));
  const list=el('ol',undefined,'connection-path connection-steps');
  for(const st of steps){const li=el('li'),from=personBy.get(st.from),to=personBy.get(st.to),said=`${name(from)}${st.words}${name(to)}`;li.append(sentence([personLink(from),st.words,personLink(to),'.']));
   const meta=el('p',undefined,'meta');meta.append(...relBadges(st.relation));const href=linkEvidence(st.relation);if(href){const ev=el('a','Evidence for this link');ev.href=href;ev.setAttribute('aria-label',`Evidence that ${said}`);meta.append(' · ',ev);}li.append(meta);const reading=connectionReading(st.relation);if(reading)li.append(reading);list.append(li);}
  connectionReview(out,steps,list);
  pairTools(out,pa,pb,steps);
  out.append(list,el('p','This path follows recorded relationships at the chosen evidence threshold. It is not a proof of kinship.','note'));}
 a.addEventListener('change',draw);b.addEventListener('change',draw);for(const n of [level,partners,uncertain])n?.addEventListener('change',draw);draw();
}
// The compare and connections forms: swap the two people, and submit draws in place (the page also updates on each choice).
function personForms(){
 for(const form of $$('[data-person-form]')){const a=$('select[name=a]',form),b=$('select[name=b]',form),swap=$('[data-person-swap]',form);if(!a||!b)continue;
  const box=menu=>menu.closest('.person-picker')?.querySelector('[role=combobox]')||menu;
  if(swap){swap.hidden=false;swap.addEventListener('click',()=>{
   const x=a.value,left=box(a).value,right=box(b).value;
   selectPerson(a,b.value);selectPerson(b,x);a.dispatchEvent(new Event('change',{bubbles:true}));
   if(!a.value)box(a).value=right;
   if(!b.value)box(b).value=left;
   if(!a.value||!b.value)box(a.value?b:a).focus();
  });}
  form.addEventListener('submit',e=>{e.preventDefault();a.dispatchEvent(new Event('change',{bubbles:true}));if(!a.value||!b.value)box(a.value?b:a).focus();});}
}
async function timeline(){
 const host=$('[data-timeline]');if(!host)return;const rows=$$('[data-event-id]',host);
 // A large site lists its decades here; the search covers every event in the shared data.
 const compact=!rows.length&&Number(host.dataset.total||0)>0&&events.length>0;if(!rows.length&&!compact)return;
 const search=el('input');search.type='search';search.placeholder='Person, date, event or place';const kinds=[...new Set(events.map(e=>e.kind))].sort();const kind=select([['','All event types'],...kinds.map(k=>[k,k])]);const from=el('input');from.type='number';from.placeholder='e.g. 1750';const to=el('input');to.type='number';to.placeholder='e.g. 1850';const clear=el('button','Clear filters');clear.type='button';clear.className='timeline-clear';clear.setAttribute('aria-label','Clear timeline filters');const bar=el('div',undefined,'toolbar');bar.append(field('Search timeline',search),field('Event type',kind),field('From year',from),field('To year',to),clear);host.before(bar);const status=el('p',undefined,'result-count');status.id='timeline-filter-status';status.setAttribute('role','status');host.before(status);
 const params=new URLSearchParams(location.search);for(const [control,key] of [[search,'q'],[kind,'kind'],[from,'from'],[to,'to']]){const value=params.get(key);if(value!==null)control.value=value;}
 const selection=await window.GenealogyReader.readSelection(data);
 const area=p=>p&&regionOfPlace(p,'Places without a broader jurisdiction');
 const country=select([['','All countries or regions'],...[...new Set(places.map(area))].sort().map(k=>[k,k])]);
 country.value=params.get('country')||'';
 if(country.options.length>1)bar.insertBefore(field('Country or region',country),clear);
 const owners=new Map(events.map(e=>[e.id,new Set(e.participant_ids||[])]));for(const p of people)for(const e of pe(p))owners.get(e.id)?.add(p.id);
 const eventYear=e=>{const m=String(e?.date||'').match(/(?:^|[^\d])(-?\d{3,4})(?=[^\d]|$)/);return m?Number(m[1]):null;};
 const bounds=()=>{const a=Number(from.value),b=Number(to.value);return {from:from.value.trim()&&Number.isFinite(a)?a:null,to:to.value.trim()&&Number.isFinite(b)?b:null};};
 const matches=(e,text)=>{const words=norm(text).trim().split(/\s+/).filter(Boolean),r=bounds(),y=eventYear(e),hay=norm([e?.date,e?.kind,eventPlace(e),e?.description,...[...(owners.get(e?.id)||[])].map(id=>name(personBy.get(id)))].join(' '));return selection.matches(owners.get(e.id))&&(!country.value||area(placeBy.get(e.place_id))===country.value)&&(!kind.value||e?.kind===kind.value)&&words.every(w=>hay.includes(w))&&(r.from===null||y!==null&&y>=r.from)&&(r.to===null||y!==null&&y<=r.to);};
 const sync=()=>{
  selection.update({from:from.value,to:to.value,country:country.value});
  keepAddress([['country',country.value],['q',search.value.trim()],['kind',kind.value],['from',from.value.trim()],['to',to.value.trim()]]);
 };let refresh=()=>{};
 selection.onchange=()=>refresh();country.addEventListener('change',()=>refresh());
 clear.addEventListener('click',()=>{selection.clear();country.value='';search.value='';kind.value='';from.value='';to.value='';sync();refresh();});
 if(compact){const index=[...host.children],results=el('ul',undefined,'record-list timeline'),LIMIT=100;results.hidden=true;host.append(results);status.setAttribute('role','status');
  const sorted=[...events].sort(byDate);
  const item=e=>{const li=el('li'),who=el('p'),place=eventPlace(e);const when=el('strong',`${eventDate(e)} · ${e.kind}`);if(e.date)when.dataset.date=e.date;li.append(when);if(place)li.append(` — ${place}`);if(e.description)li.append(el('p',e.description));[...(owners.get(e.id)||[])].forEach((id,i)=>{if(i)who.append(', ');who.append(linkTo(id,name(personBy.get(id))));});li.append(who);return li;};
  refresh=()=>{sync();const r=bounds(),has=selection.members||country.value||search.value.trim()||kind.value||r.from!==null||r.to!==null;if(!has){results.hidden=true;index.forEach(n=>n.hidden=false);status.textContent=`${events.length.toLocaleString()} events, one page per decade. Search to find events across every decade.`;return;}
   const found=sorted.filter(e=>matches(e,search.value));results.replaceChildren(...found.slice(0,LIMIT).map(item));results.hidden=false;index.forEach(n=>n.hidden=true);status.textContent=found.length>LIMIT?`The first ${LIMIT} of ${found.length.toLocaleString()} matching events, in date order. Refine the search to see the others.`:`${found.length.toLocaleString()} of ${plural(events.length,'event')} shown${(r.from!==null||r.to!==null)?' · events without a recorded year are excluded by the year filter':''}`;};
  search.addEventListener('input',refresh);for(const n of [kind,from,to])n.addEventListener('input',refresh);refresh();return;}
 refresh=()=>{sync();let count=0;rows.forEach(row=>{const event=eventBy.get(row.dataset.eventId);row.hidden=!matches(event,search.value);if(!row.hidden)count++;});const r=bounds();status.textContent=`${count} of ${plural(rows.length,'event')} shown${(r.from!==null||r.to!==null)?' · events without a recorded year are excluded by the year filter':''}`;};search.addEventListener('input',refresh);for(const n of [kind,from,to])n.addEventListener('input',refresh);refresh();
}
function sourceSearch(){
 const host=$('[data-sources]');if(!host)return;const rows=$$('[data-source-id]',host);if(!rows.length)return;const input=el('input');input.type='search';input.placeholder='Title, repository or source type';const bar=el('div',undefined,'toolbar');bar.append(field('Search sources',input));host.before(bar);const count=el('p',undefined,'result-count');host.before(count);
 // Paged bibliographies load the complete search index here alone.
 const all=window.GENEALOGY_SOURCE_INDEX||[];
 if(Number(host.dataset.total||0)>rows.length&&all.length>rows.length){const pages=$('[data-source-pages]'),results=el('ul',undefined,'record-list'),LIMIT=100;results.hidden=true;host.after(results);count.setAttribute('role','status');
  const text=new Map(all.map(s=>[s.id,norm([s.title,s.author,s.publication,s.source_type,s.repository].join(' '))]));const sorted=[...all].sort((a,b)=>String(a.title).localeCompare(String(b.title))||a.id.localeCompare(b.id));
  const item=s=>{const li=el('li'),a=el('a',s.title||s.id);a.href=root+s.url;li.append(a);const meta=[s.author,s.publication,s.source_type,s.repository].filter(Boolean).join(' · ');if(meta)li.append(el('p',meta,'meta'));return li;};
  const show=()=>{const words=norm(input.value).trim().split(/\s+/).filter(Boolean);const searching=words.length>0;host.hidden=searching;if(pages)pages.hidden=searching;results.hidden=!searching;if(!searching){count.textContent=`${all.length.toLocaleString()} sources, ${rows.length} on this page. Search to find any source.`;return;}
   const found=sorted.filter(s=>words.every(w=>text.get(s.id).includes(w)));results.replaceChildren(...found.slice(0,LIMIT).map(item));
   count.textContent=found.length>LIMIT?`The first ${LIMIT} of ${found.length.toLocaleString()} matching sources. Refine the search to see the others.`:`${found.length.toLocaleString()} of ${plural(all.length,'source')} shown`;};
  input.addEventListener('input',show);show();return;}
 const draw=()=>{let shown=0;rows.forEach(r=>{r.hidden=!norm(r.textContent).includes(norm(input.value));if(!r.hidden)shown++;});$$('[data-source-type]',host).forEach(s=>{s.hidden=$$('[data-source-id]',s).every(r=>r.hidden);});count.textContent=`${shown} of ${plural(rows.length,'source')} shown`;};input.addEventListener('input',draw);draw();
}
// Study statuses as the pages word them (labels.CLAIM_STATUS and RESEARCH_STATUS).
const STUDY_STATUS={asserted:'Asserted',supported:'Supported',disputed:'Disputed',rejected:'Rejected',open:'Open',draft:'Draft',closed:'Closed',resolved:'Resolved',final:'Final',abandoned:'Set aside',superseded:'Superseded',confirmed:'Confirmed',reviewed:'Reviewed',published:'Published','in progress':'In progress','in-progress':'In progress'};
function studySearch(){
 const host=$('[data-studies]');if(!host)return;const cards=$$('[data-study-id]',host);if(!cards.length)return;const input=el('input');input.type='search';input.placeholder='Title, summary or person';const bar=el('div',undefined,'toolbar');bar.append(field('Search studies',input));host.before(bar);const count=el('p',undefined,'result-count');host.before(count);
 // Titles, summaries and the names of the people each study links; never the study's body.
 const all=list('studies'),studyBy=new Map(all.map(s=>[s.id,s])),urls=Object.fromEntries(Object.entries(data.site?.study_urls||{}).map(([id,url])=>[id,window.GENEALOGY_SITE_DATA?root+url:url]));
 const linked=s=>(s?.related_ids||[]).filter(id=>personBy.has(id)).map(id=>name(personBy.get(id)));
 // A large site writes out the most recently updated studies only; the search covers every study in the shared data.
 if(Number(host.dataset.total||0)>cards.length&&all.length>cards.length){const pages=$('[data-study-pages]'),results=el('ul',undefined,'record-list'),LIMIT=100;results.hidden=true;host.after(results);count.setAttribute('role','status');
  const text=new Map(all.map(s=>[s.id,norm([s.title,s.summary,...linked(s)].join(' '))]));const sorted=[...all].sort((a,b)=>String(b.updated_on||'').localeCompare(String(a.updated_on||''))||String(b.title).localeCompare(String(a.title)));
  const item=s=>{const li=el('li'),a=el('a',s.title||s.id),meta=el('p');if(urls[s.id])a.href=urls[s.id];li.append(a);meta.append(statusBadge(s.status,STUDY_STATUS[String(s.status||'').toLowerCase()]||s.status||'Draft'));if(s.updated_on)meta.append(' ',el('span',`Updated ${s.updated_on}`,'meta'));li.append(meta);return li;};
  const show=()=>{const words=norm(input.value).trim().split(/\s+/).filter(Boolean);const searching=words.length>0;host.hidden=searching;if(pages)pages.hidden=searching;results.hidden=!searching;if(!searching){count.textContent=`${all.length.toLocaleString()} studies, the ${cards.length} most recently updated on this page. Search to find any study.`;return;}
   const found=sorted.filter(s=>words.every(w=>text.get(s.id).includes(w)));results.replaceChildren(...found.slice(0,LIMIT).map(item));
   count.textContent=found.length>LIMIT?`The first ${LIMIT} of ${found.length.toLocaleString()} matching studies, most recently updated first. Refine the search to see the others.`:`${found.length.toLocaleString()} of ${plural(all.length,'study')} shown`;};
  input.addEventListener('input',show);show();return;}
 const texts=new Map(cards.map(c=>[c,norm([c.textContent,...linked(studyBy.get(c.dataset.studyId))].join(' '))]));
 const draw=()=>{const words=norm(input.value).trim().split(/\s+/).filter(Boolean);let shown=0;cards.forEach(c=>{c.hidden=!words.every(w=>texts.get(c).includes(w));if(!c.hidden)shown++;});count.textContent=`${shown} of ${plural(cards.length,'study')} shown`;};input.addEventListener('input',draw);draw();
}
function map(){
 const host=$('#map-output');if(!host)return;
 const located=places.filter(p=>typeof p.latitude==='number'&&typeof p.longitude==='number'&&Number.isFinite(p.latitude)&&Number.isFinite(p.longitude)&&Math.abs(p.latitude)<=90&&Math.abs(p.longitude)<=180);
 const geography=host.closest('[data-geography]');
 const areaMap=geography?.dataset.geography==='families';
 const familyMap=geography?.dataset.geography==='advanced-map';
 const recordMap=geography?.dataset.geography==='map';
 let spread,recordPins;
 const startGeography=(draw,fitPlaces)=>window.GenealogyGeography?.({geography,host,draw,fitPlaces,broad:BROAD,people,personBy,places,placeBy,
  events,relationships,links,name,personId,personIdentifiers,year,pe,vitalRecord,lifespan,regionOfPlace,assess,PARENT_KINDS,relativeIndex,givenPart,surnamePart,surnameFacets,svgEl});
 if(!located.length){if(geography)startGeography(null);return;}
 const panel=el('div',undefined,'map-panel'),svg=svgEl('svg',{viewBox:'0 0 900 470',role:'group',tabindex:0,'aria-label':'Interactive recorded places on a Natural Earth world overview','aria-describedby':'map-instructions'});const xy=(lon,lat)=>[(lon+180)*2.5,(90-lat)*2.5];
 for(let lon=-180;lon<=180;lon+=30){const [x]=xy(lon,0);svg.append(svgEl('path',{d:`M${x} 0V450`,class:'map-grid'}));}for(let lat=-60;lat<=60;lat+=30){const [,y]=xy(0,lat);svg.append(svgEl('path',{d:`M0 ${y}H900`,class:'map-grid'}));}
 // Bundled public-domain Natural Earth geometry; no external tiles or network service.
 svg.append(svgEl('image',{href:new URL('world.svg',scriptSource).href,x:0,y:0,width:900,height:450,'pointer-events':'none'}));
 const info=el('p','Select a marker to inspect its recorded place.','map-caption');info.setAttribute('aria-live','polite');const markers=[];
 const placeUrls=Object.fromEntries(Object.entries(data.site?.place_urls||{}).map(([id,url])=>[id,window.GENEALOGY_SITE_DATA?root+url:url]));
 // An event's people are its participants and anyone listing it among their own events; each counts under its canonical surname.
 const who=new Map;for(const [pid,evs] of eventsByPerson)for(const id of evs.keys()){if(!who.has(id))who.set(id,new Set);who.get(id).add(pid);}
 const atPlace=new Map(located.map(p=>[p.id,[]])),surnamePlaces=new Map,spellings=new Map;
 for(const e of events){const here=atPlace.get(e.place_id);if(!here)continue;const surnames=new Set;for(const pid of who.get(e.id)||[]){const s=surnameOf(personBy.get(pid)),c=canonical(s);if(!c)continue;surnames.add(c);if(!surnamePlaces.has(c)){surnamePlaces.set(c,new Set);spellings.set(c,new Set);}surnamePlaces.get(c).add(e.place_id);if(s!==c)spellings.get(c).add(s);}here.push({e,y:year(e.date),surnames});}
 let filtered=false,version=0,listed='';const list=el('ul',undefined,'map-cluster-places');list.hidden=true;
 const coordinate=v=>String(v);
 located.forEach(p=>{const [cx,cy]=xy(p.longitude,p.latitude),coords=`${coordinate(p.latitude)}, ${coordinate(p.longitude)}`,label=`${p.name} · ${coords}${p.precision?` · located to ${p.precision} level`:''}`,group=svgEl('g',{class:'map-marker'}),hit=svgEl('circle',{cx,cy,r:12,fill:'transparent','pointer-events':'all'}),node=svgEl('circle',{cx,cy,r:5,class:`map-point${BROAD.has(p.precision)?' broad':''}`,tabindex:0,role:'button','aria-label':label});const title=svgEl('title');title.textContent=label;node.append(title);const m={p,group,node,hit,label,x:cx,y:cy,on:true,text:fold(p.name),all:atPlace.get(p.id),matched:atPlace.get(p.id)};const inspect=()=>{if(geography){host.dispatchEvent(new CustomEvent('placepicked',{detail:p}));return;}const n=m.matched.length,total=m.all.length;listed='';list.hidden=true;list.replaceChildren();info.textContent=`${p.name} · ${filtered&&n!==total?`${n} of ${total} recorded events match the filters`:`${total} recorded event${total===1?'':'s'}`} · ${coords}${p.precision?` · located to ${p.precision} level`:''}`;};group.addEventListener('click',inspect);node.addEventListener('focus',inspect);node.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();inspect();}});group.append(hit,node);svg.append(group);markers.push(m);});
 // Places closer than about 12 screen pixels merge into one counted marker, regrouped whenever the zoom or the filters change.
 const layer=svgEl('g',{class:'map-clusters'});svg.append(layer);let grouping='';
 function cluster(factor){const key=`${factor}|${version}`;if(key===grouping)return;grouping=key;const active=document.activeElement,inside=active!==svg&&svg.contains(active),reach=12*factor,cells=new Map,shown=markers.filter(m=>m.on),groups=[];
  for(const m of shown){const k=`${Math.floor(m.x/reach)},${Math.floor(m.y/reach)}`;if(!cells.has(k))cells.set(k,[]);cells.get(k).push(m);m.taken=false;}
  for(const m of shown){if(m.taken)continue;const g=[],gx=Math.floor(m.x/reach),gy=Math.floor(m.y/reach);for(let i=-1;i<=1;i++)for(let j=-1;j<=1;j++)for(const o of cells.get(`${gx+i},${gy+j}`)||[])if(!o.taken&&Math.hypot(o.x-m.x,o.y-m.y)<reach){o.taken=true;g.push(o);}groups.push(g);}
  // Markers that would still overlap on screen merge too, so no badge hides another.
  let gs=groups.map(g=>({g,x:g.reduce((s,m)=>s+m.x,0)/g.length,y:g.reduce((s,m)=>s+m.y,0)/g.length}));
  for(let pass=0;pass<8;pass++){const span=(recordPins?50:30)*factor,grid=new Map;let changed=false;gs.forEach(a=>{const k=`${Math.floor(a.x/span)},${Math.floor(a.y/span)}`;if(!grid.has(k))grid.set(k,[]);grid.get(k).push(a);});
   for(const a of gs){if(a.dead)continue;const ax=Math.floor(a.x/span),ay=Math.floor(a.y/span);for(let i=-1;i<=1;i++)for(let j=-1;j<=1;j++)for(const b of grid.get(`${ax+i},${ay+j}`)||[])if(b!==a&&!b.dead&&Math.hypot(a.x-b.x,a.y-b.y)<(markerRadius(a.g)+markerRadius(b.g))*factor){a.x=(a.x*a.g.length+b.x*b.g.length)/(a.g.length+b.g.length);a.y=(a.y*a.g.length+b.y*b.g.length)/(a.g.length+b.g.length);a.g.push(...b.g);b.dead=true;changed=true;}}
   gs=gs.filter(a=>!a.dead);if(!changed)break;}
  markers.forEach(m=>{m.group.style.display=m.on?'':'none';});
  const merged=gs.filter(a=>a.g.length>1);layer.replaceChildren(...merged.map(a=>{a.g.forEach(m=>{m.group.style.display='none';});a.marker=clusterMarker(a,factor);return a.marker;}));
  recordPins?.prepare(gs,factor);
  // The place list describes one cluster; once that cluster has split or changed it is withdrawn.
  if(listed&&!merged.some(a=>JSON.stringify(a.g.map(m=>m.p.id).sort())===listed)){listed='';list.hidden=true;list.replaceChildren();info.textContent='Select a marker to inspect its recorded place.';}
  // A marker that merges or is filtered away while focused hands focus back to the map.
  if(inside&&(!active.isConnected||active.closest('.map-marker')?.style.display==='none'))svg.focus();}
 // Screen radius in pixels: a place's own marker, or a cluster's badge growing slowly with its count.
 const markerRadius=g=>recordPins?recordPins.groupRadius(g):g.length>1?9+Math.min(6,Math.log2(g.length)*1.5):areaMap?12:g[0].node.classList.contains('broad')?10:5;
 function mapLayers(group,node,label,rows){
  const early=rows.some(r=>r.overlay==='early'), timeline=rows.some(r=>r.overlay==='timeline');
  const key=early&&timeline?'both':early?'early':timeline?'timeline':'';
  if(key)group.dataset.layer=key;else delete group.dataset.layer;
  const description=label+(early?' · early documentary records':'')+(timeline?' · Y-DNA timeline context':'');
  node.setAttribute('aria-label',description);node.querySelector('title').textContent=description;
 }
 function clusterMarker({g,x:cx,y:cy},factor){const sorted=[...g].sort((a,b)=>a.p.name.localeCompare(b.p.name)||a.p.id.localeCompare(b.p.id)),LIMIT=50;
  const label=`${g.length} places: ${sorted.slice(0,5).map(m=>m.p.name).join('; ')}${g.length>5?` and ${g.length-5} more`:''}`;
  const group=svgEl('g',{class:'map-marker map-cluster'}),hit=svgEl('circle',{cx,cy,r:16*factor,fill:'transparent','pointer-events':'all'}),node=svgEl('circle',{cx,cy,r:markerRadius(g)*factor,class:'map-cluster-point',tabindex:0,role:'button','aria-label':label,'stroke-width':1.5*factor}),badge=svgEl('text',{x:cx,y:cy,class:'map-cluster-count','font-size':10*factor,'aria-hidden':'true'}),title=svgEl('title');title.textContent=label;node.append(title);badge.textContent=String(g.length);
  if(geography)mapLayers(group,node,label,g.flatMap(m=>m.matched));
  const unit=geography?'record':'event';
  const inspect=()=>{const n=g.reduce((s,m)=>s+m.matched.length,0);info.textContent=`${g.length} places close together at this zoom · ${n} ${filtered?'matching ':''}${unit}${n===1?'':'s'}. Zoom in to separate them${g.length>LIMIT?`; the first ${LIMIT} by name are listed`:''}.`;
   list.replaceChildren(...sorted.slice(0,LIMIT).map(m=>{const li=el('li'),url=placeUrls[m.p.id];if(url){const a=el('a',m.p.name);a.href=url;li.append(a);}else li.append(m.p.name);li.append(` · ${m.matched.length} ${unit}${m.matched.length===1?'':'s'}`);
   if(geography){
    const button=el('button','Inspect');button.type='button';button.setAttribute('aria-label','Inspect '+m.p.name);
    button.onclick=()=>{host.dispatchEvent(new CustomEvent('placepicked',{detail:m.p}));geography.querySelector('.place-inspector h2, .place-inspector h3')?.scrollIntoView({block:'nearest'});};
    li.append(' ',button);
   }
   return li;}));list.hidden=false;listed=JSON.stringify(g.map(m=>m.p.id).sort());};
  const expand=()=>{inspect();spread?.(sorted,node,cx,cy,factor);};
  group.addEventListener('click',expand);node.addEventListener('focus',inspect);
  node.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();expand();}});
  group.append(hit,node);if(!recordPins)group.append(badge);return group;}
 // Filters: a place stays on the map while one of its events falls in the year range, is of the chosen type and names someone of the chosen surname.
 const search=el('input'),from=el('input'),to=el('input');search.type='search';search.placeholder='Place name';for(const [n,hint] of [[from,'e.g. 1750'],[to,'e.g. 1900']]){n.type='number';n.min='1';n.max='9999';n.placeholder=hint;}
 const kinds=[...new Set([...atPlace.values()].flat().map(r=>r.e.kind).filter(Boolean))].sort(),kind=select([['','All event types'],...kinds.map(k=>[k,k])]);
 const surname=select([['','All surnames'],...[...surnamePlaces].sort((a,b)=>a[0].localeCompare(b[0])).map(([s,at])=>{const other=[...spellings.get(s)].sort((a,b)=>a.localeCompare(b));return[s,`${s} (${at.size} place${at.size===1?'':'s'}${other.length?`, incl. ${other.join(', ')}`:''})`];})]);
 const bar=el('div',undefined,'toolbar map-filters'),status=el('p',undefined,'result-count'),query=field('Search places',search);status.setAttribute('role','status');query.className='grow';bar.append(query,field('Event year from',from),field('Event year to',to));if(kinds.length)bar.append(field('Event type',kind));if(surnamePlaces.size)bar.append(field('Surname',surname));
 const num=v=>v===''||!Number.isFinite(Number(v))?null:Number(v);
 function apply(){const words=fold(search.value).trim().split(/\s+/).filter(Boolean),lo=num(from.value),hi=num(to.value),k=kind.value,s=surname.value;filtered=lo!==null||hi!==null||!!k||!!s;let shown=0,count=0;
  for(const m of markers){m.matched=filtered?m.all.filter(r=>(lo===null||r.y!==null&&r.y>=lo)&&(hi===null||r.y!==null&&r.y<=hi)&&(!k||r.e.kind===k)&&(!s||r.surnames.has(s))):m.all;m.on=words.every(w=>m.text.includes(w))&&(!filtered||m.matched.length>0);if(m.on){shown++;count+=m.matched.length;}}
  status.textContent=`${shown.toLocaleString()} of ${markers.length.toLocaleString()} places shown · ${count.toLocaleString()} event${count===1?'':'s'}`;version++;render();}
 [search,from,to].forEach(n=>n.addEventListener('input',apply));[kind,surname].forEach(n=>n.addEventListener('change',apply));
 let box={x:0,y:0,w:900,h:470};
 const aspect=()=>(recordMap||familyMap||areaMap)&&svg.clientWidth&&svg.clientHeight?svg.clientHeight/svg.clientWidth:470/900;
 function render(){
  if(recordMap||familyMap||areaMap){
   const height=box.w*aspect();box.y+=(box.h-height)/2;box.h=height;
   host.dispatchEvent(new CustomEvent('mapviewport',{detail:{...box}}));
  }
  svg.setAttribute('viewBox',`${box.x} ${box.y} ${box.w} ${box.h}`);const factor=box.w/(svg.clientWidth||900);markers.forEach(({node,hit,rank,matched})=>{
   node.setAttribute('r',(recordPins?recordPins.radius(matched.length):areaMap?12:node.classList.contains('broad')?10:5)*factor);
   node.style.strokeWidth=String(recordPins?1.5:1.5*factor);
   hit.setAttribute('r',12*factor);
   if(rank)rank.setAttribute('font-size',Math.min(12,34/rank.textContent.length)*factor);
  });
  cluster(factor);
  recordPins?.position(box,factor);
 }
 const point=e=>{const p=svg.createSVGPoint();p.x=e.clientX;p.y=e.clientY;const matrix=svg.getScreenCTM();return matrix?p.matrixTransform(matrix.inverse()):{x:box.x+box.w/2,y:box.y+box.h/2};};
 function zoom(factor,center={x:box.x+box.w/2,y:box.y+box.h/2}){const w=Math.min(1800,Math.max(familyMap||recordMap||svg.querySelector('.family-boundary') ? .0025 : areaMap? .5 : 12.5,box.w*factor)),ratio=w/box.w;box={x:center.x-(center.x-box.x)*ratio,y:center.y-(center.y-box.y)*ratio,w,h:box.h*ratio};render();}
 const controls=el('div',undefined,'tree-controls map-controls'),minus=el('button','−'),plus=el('button','+'),fit=el('button','Fit places'),world=el('button','World');minus.setAttribute('aria-label','Zoom map out');plus.setAttribute('aria-label','Zoom map in');fit.setAttribute('aria-label','Fit map to places shown');world.setAttribute('aria-label','Reset map to world view');world.title='Reset map to world view';fit.dataset.mapFit='';world.dataset.mapWorld='';controls.append(minus,plus,fit,world);minus.addEventListener('click',()=>zoom(1.3));plus.addEventListener('click',()=>zoom(1/1.3));world.addEventListener('click',()=>{box={x:0,y:0,w:900,h:470};render();});
 function fitMarkers(rows){
  if(!rows.length)return;
  let left=Infinity,right=-Infinity,top=Infinity,bottom=-Infinity,outlined=false;
  for(const m of rows){
   left=Math.min(left,m.x);right=Math.max(right,m.x);
   top=Math.min(top,m.y);bottom=Math.max(bottom,m.y);
   const bounds=areaMap&&m.matched[0]?.boundary?.bounds;
   if(bounds){
    outlined=true;
    left=Math.min(left,bounds[0]);top=Math.min(top,bounds[1]);
    right=Math.max(right,bounds[2]);bottom=Math.max(bottom,bounds[3]);
   }
  }
  const ratio=aspect(),minimum=outlined ? .03 : (familyMap||recordMap) ? .5 : areaMap ? 8 : 35;
  const w=Math.min(900,Math.max(minimum,(right-left)*1.3,(bottom-top)*1.3/ratio)),h=w*ratio;
  box={x:(left+right-w)/2,y:(top+bottom-h)/2,w,h};render();
 }
 fit.addEventListener('click',()=>{
  const visible=markers.filter(m=>m.on);
  fitMarkers(visible.length?visible:markers);
 });
 let drag;
 svg.addEventListener('pointerdown',e=>{
  if(!e.isPrimary||e.button!==0||e.target.closest('.map-marker,.map-spread'))return;
  drag={p:point(e),x:e.clientX,y:e.clientY,id:e.pointerId};
  if(!e.target.closest('.family-boundary'))svg.setPointerCapture(e.pointerId);
 });
 svg.addEventListener('pointermove',e=>{
  if(!drag||drag.id!==e.pointerId)return;
  if(!e.buttons){drag=null;return;}
  if(!svg.hasPointerCapture(e.pointerId)){
   if(Math.hypot(e.clientX-drag.x,e.clientY-drag.y)<5)return;
   svg.setPointerCapture(e.pointerId);
  }
  const p=point(e);box.x+=drag.p.x-p.x;box.y+=drag.p.y-p.y;render();
 });
 for(const event of ['pointerup','pointercancel','lostpointercapture'])svg.addEventListener(event,e=>{
  if(drag?.id===e.pointerId&&(event!=='lostpointercapture'||e.target===svg))drag=null;
 });
 svg.addEventListener('wheel',e=>{e.preventDefault();zoom(e.deltaY>0?1.15:1/1.15,point(e));},{passive:false});svg.addEventListener('keydown',e=>{if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','+','=','-','Home'].includes(e.key))return;e.preventDefault();if(e.key==='ArrowLeft')box.x-=box.w*.08;if(e.key==='ArrowRight')box.x+=box.w*.08;if(e.key==='ArrowUp')box.y-=box.h*.08;if(e.key==='ArrowDown')box.y+=box.h*.08;if(e.key==='+'||e.key==='=')zoom(1/1.3);if(e.key==='-')zoom(1.3);if(e.key==='Home')box={x:0,y:0,w:900,h:470};render();});
 const instructions=el('p','Drag to pan; use the wheel or +/− to zoom. Keyboard: arrows pan, +/− zoom, Home returns to the world. Markers keep their screen size; places closer together than a marker merge into one counted marker until you zoom in. The filters keep a place while one of its events matches; Fit places frames the places shown, keeping a minimum regional span. Coordinates are the supplied values.','hint');instructions.id='map-instructions';panel.append(svg,info,list);
 if(geography){
  if(familyMap)instructions.textContent='Drag or use the arrow keys to pan. Zoom with + and −. Home returns to the world. Choose a counted pin to inspect nearby places. Fit places frames all visible pins.';
  host.replaceChildren(controls,panel,instructions);
  if(recordMap)recordPins=window.GenealogyRecordMap.pins({svg,svgEl});
  const routes=svgEl('g',{'pointer-events':'none'});svg.insertBefore(routes,markers[0].group);
  const basemap=el('button','Base map');basemap.type='button';basemap.setAttribute('aria-pressed','true');
  basemap.onclick=()=>{
   const show=basemap.getAttribute('aria-pressed')!=='true';
   basemap.setAttribute('aria-pressed',String(show));$('image',svg).style.display=show?'':'none';
  };
  controls.append(basemap);
  for(const [symbol,dir] of [['←','Left'],['↑','Up'],['↓','Down'],['→','Right']]){
   const pan=el('button',symbol);pan.type='button';pan.setAttribute('aria-label','Pan '+dir.toLowerCase());
   pan.onclick=()=>svg.dispatchEvent(new KeyboardEvent('keydown',{key:'Arrow'+dir}));controls.append(pan);
  }
  const draw=(at,paths,refit)=>{
   for(const m of markers){
    m.matched=at.get(m.p.id)||[];m.on=m.matched.length>0;
    const number=areaMap&&m.matched[0]?.rank;
    if(number){
     if(!m.rank){
      m.rank=svgEl('text',{x:m.x,y:m.y,'text-anchor':'middle','dominant-baseline':'central',
       'aria-hidden':'true','pointer-events':'none',class:'area-map-rank'});
      m.group.append(m.rank);
     }
     m.rank.textContent=String(number);
    }
    mapLayers(m.group,m.node,number?number+'. '+m.label:m.label,m.matched);
    const groups=new Set(m.matched.map(r=>r.group).filter(Boolean));
    m.node.setAttribute('data-line',groups.size>1?'both':[...groups][0]||'');
   }
   routes.replaceChildren();list.hidden=true;list.replaceChildren();listed='';
   info.textContent='Select a marker to inspect its records.';
   for(const [colour,points,assessment,words] of paths){
    const coords=points.map(p=>xy(p.longitude,p.latitude).join(',')).join(' ');
    const line=svgEl('polyline',{points:coords,fill:'none',stroke:colour,'stroke-width':2,'vector-effect':'non-scaling-stroke',opacity:.82});
    line.setAttribute('class',assessment?'relationship-line':'movement-line');
    if(assessment)line.dataset.assessment=assessment;
    if(words){const title=svgEl('title');title.textContent=words;line.append(title);}
    routes.append(line);
   }
   version++;if(refit&&at.size)fit.click();else render();
  };
  if(recordMap||familyMap){
   minus.id='r-map-zoom-out';plus.id='r-map-zoom-in';fit.id='r-map-fit';
   instructions.textContent='Drag or use the arrow keys to pan. Zoom with + and −. Home returns to the world. Choose a point or a location to read its records.';
   host.addEventListener('maplocate',({detail:p})=>{
    const [x,y]=xy(p.longitude,p.latitude);
    const w=Math.min(box.w,BROAD.has(p.precision)?24:.35),h=w*aspect();
    box={x:x-w/2,y:y-h/2,w,h};render();
   });
  }
  startGeography(draw,ids=>fitMarkers(markers.filter(m=>m.on&&ids.has(m.p.id))));
  if(recordMap||familyMap){
   spread=window.GenealogyMapNavigation({host,panel,svg,controls,svgEl,world:new URL('world.svg',scriptSource).href,info});
   host.dispatchEvent(new CustomEvent('mapviewport',{detail:{...box}}));
  }
  if(typeof ResizeObserver==='function')new ResizeObserver(render).observe(svg);
  return;
 }
 host.replaceChildren(bar,status,controls,panel,instructions,el('p',`${located.length} of ${places.length} places have supplied coordinates. Natural Earth overview; no geocoding or online map services. Places without coordinates remain in the list below.`,'hint'));apply();if(typeof ResizeObserver==='function')new ResizeObserver(render).observe(svg);
}
// The home page is written in full by the build, so it needs nothing from the shared data.
function overview(){}
// Native dialogs keep keyboard focus inside the active tool. Older browsers
// keep the inline search and saved-items panel.
function readerDialog(dialog,dismiss){
 dialog.addEventListener('cancel',event=>{event.preventDefault();dismiss();});
 dialog.addEventListener('click',event=>{
  if(event.target!==dialog)return;
  const r=dialog.getBoundingClientRect();
  if(event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom)dismiss();
 });
}
function bookmarks(){
 const {node,anchor,readIndex,download,base,current:route,storage} = window.GenealogyReader;
 const current = document.body.dataset.personId;
 const id = current || 'page:' + route;
 const key = 'bookmarks';
 let saved = new Map(), directory, storageOK = true;
 const read = () => {
  try {
   const value = JSON.parse(localStorage.getItem(storage.key(key)) || '[]');
   saved = new Map((Array.isArray(value) ? value : []).filter(r => r && typeof r.id === 'string' &&
    typeof r.u === 'string').map(r => [r.id,r.u]));
  } catch (_) {storageOK = false;}
 };
 const write = () => {storageOK = storage.set(key,[...saved].map(([id,u])=>({id,u})));};
 if(!portable)read();
 const modal=typeof window.HTMLDialogElement?.prototype.showModal==='function';
 const toggle=node('button',null,'notebook-toggle'),panel=node(modal?'dialog':'section',null,'saved-people-panel');
 toggle.setAttribute('aria-haspopup','dialog');
 toggle.type='button';toggle.setAttribute('aria-expanded','false');toggle.setAttribute('aria-controls','saved-people-panel');
 panel.id='saved-people-panel';panel.hidden=true;panel.setAttribute('role','dialog');panel.setAttribute('aria-labelledby','notebook-title');
 const heading=node('h2','Saved people and pages');heading.id='notebook-title';
 const close=node('button',modal?'Esc':'Close','notebook-close');close.type='button';close.setAttribute('aria-label',modal?'Close saved people (Esc)':'Close saved people');
 const note=node('p','Saved in this browser for this site. Choose two people to compare their evidence.','hint');
 const status=node('p','','notebook-status');status.setAttribute('role','status');
 const listNode=node('ul',null,'notebook-people'),actions=node('div',null,'notebook-actions');
 const compare=node('a','Compare selected','button');compare.hidden=true;
 const exportBtn=node('button','Export notebook');exportBtn.type='button';
 actions.append(compare,exportBtn);panel.append(heading,close,note,status,listNode,actions);
 // A page bookmark only stores the route. On every visit the title and address
 // come from the current public index, never from untrusted local storage.
 function togglePerson(pid,url){
  if(saved.has(pid))saved.delete(pid);else saved.set(pid,url);
  if(!portable)write();
  render();announce(!portable&&storageOK?'Notebook updated.':'Saved for this visit only.');
 }
 function syncPerson(b){
  const pid=b.dataset.notebookId,savedHere=saved.has(pid),p=personBy.get(pid);
  b.textContent=savedHere?'★ Saved':'☆ Save';
  b.setAttribute('aria-pressed',String(savedHere));
  b.setAttribute('aria-label',(savedHere?'Remove ':'Save ')+name(p)+(savedHere?' from notebook':' to notebook'));
  b.title=b.getAttribute('aria-label');
 }
 window.GenealogyReader.hasSavedPerson = pid => saved.has(pid);
 window.GenealogyReader.savePerson = pid => {
  const b=node('button',null,'button button-quiet save-profile');
  b.type='button';b.dataset.notebookId=pid;
  syncPerson(b);
  b.onclick=()=>togglePerson(pid,data.site.people_urls[pid]);
  return b;
 };
 // The downloadable atlas keeps a selection for this visit only.
 if(portable)return;
 const extraRoute = url => /^(?:references\/r-|branches\/g-|dna\/)/.test(url);
 const canSave=current || window.GenealogyReader.nav.some(r=>r.u===route) ||
   /^(?:places\/pl-|studies\/s-|(?:references\/r-|branches\/g-)[0-9a-f]{64}\.html$|dna\/)/.test(route);
 const star=canSave?node('button',null,current?'':'save-page'):null;
 if(star){
  star.type='button';
  if(current){star.dataset.bookmarkPerson='';($('.dossier-actions')||$('main')).append(star);}
  else{star.dataset.bookmarkPage='';$('.site-sidebar').append(star);}
 }
 function updateSelection(){
  const ids=$$('input:checked',listNode).map(n=>n.value);
  compare.hidden=ids.length!==2;
  if(!compare.hidden){const url=new URL('compare.html',base);url.searchParams.set('a',ids[0]);url.searchParams.set('b',ids[1]);compare.href=url.href;}
  status.textContent=(saved.size?`${saved.size} saved · ${ids.length} selected.`:'No saved people or pages yet.')+
   (!storageOK?' Browser storage is unavailable. Changes last only for this visit.':'');
 }
 function render(){
  if(directory)for(const [key,url] of saved)if(!directory.has(url))saved.delete(key);
  $$('[data-notebook-id]').forEach(syncPerson);
  window.dispatchEvent(new Event('genealogy:notebookchange'));
  if(portable)return;
  toggle.textContent=`Saved people and pages${saved.size?` (${saved.size})`:''}`;
  toggle.title=toggle.textContent;
  toggle.setAttribute('aria-label',toggle.textContent);
  toggle.dataset.total=String(saved.size);
  if(star){
   star.textContent=saved.has(id)?(storageOK?'★ Saved on this device':'★ Saved for this visit'):(current?'☆ Save on this device':'☆ Save this page');
   star.setAttribute('aria-pressed',String(saved.has(id)));
  }
  listNode.replaceChildren();compare.hidden=true;exportBtn.disabled=!directory||!saved.size;
  if(directory)for(const [key,url] of saved){
   const row=directory.get(url),li=node('li');
   if(row.k==='person'){
    const check=node('input');check.type='checkbox';check.value=key;check.setAttribute('aria-label',`Select ${row.t} for comparison`);
    check.addEventListener('change',updateSelection);li.append(check);
   }else li.append(node('span','★'));
   const details=node('div'),link=anchor(new URL(row.u,base).href,row.t);
   details.append(link);if(row.s)details.append(node('span',row.s,'meta'));
   const remove=node('button','Remove','notebook-remove');remove.type='button';
   remove.setAttribute('aria-label',`Remove ${row.t} from saved people and pages`);
   remove.onclick=()=>{saved.delete(key);write();render();close.focus();};
   li.append(details,remove);listNode.append(li);
  }
  updateSelection();
 }
 function hide(){
  if(panel.open)panel.close();
  panel.hidden=true;toggle.setAttribute('aria-expanded','false');toggle.focus({preventScroll:true});
 }
 if(modal)readerDialog(panel,hide);
 toggle.onclick=async()=>{
  if(!panel.hidden){hide();return;}
  panel.hidden=false;toggle.setAttribute('aria-expanded','true');
  if(modal)panel.showModal();
  close.focus({preventScroll:true});
  if(!directory){
   status.textContent='Loading saved people…';
   const includeRecords=extraRoute(route)||[...saved.values()].some(extraRoute);
   try {directory=new Map((await readIndex(includeRecords)).filter(r=>r.u && r.t).map(r=>[r.u,r]));render();}
   catch(_){status.textContent='Saved people could not be loaded. Close and reopen to try again.';}
  }
 };
 close.onclick=hide;
 document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!panel.hidden){e.preventDefault();hide();}});
 document.addEventListener('pointerdown',e=>{if(!panel.hidden&&!panel.contains(e.target)&&!toggle.contains(e.target)&&e.target!==star)hide();});
 if(star)star.onclick=()=>togglePerson(id,route);
 exportBtn.onclick=()=>{
  if(!directory)return;
  const rows=[...saved].map(([key,url])=>{
   const row=directory.get(url);
   return {id:key,name:row.t,url:new URL(row.u,base).href};
  });
  download('saved-people.json',JSON.stringify(rows,null,2)+'\n');
 };
 window.addEventListener('storage',e=>{if(e.key===storage.key(key)||e.key===null){read();render();}});
 $('.site-header').append(toggle);document.body.append(panel);render();
}
// Site search in the top bar: people, places, studies, sources, findings and questions by title.
// The index (a title and one short line per record) loads on first use as a script, which works from file:// as well.
const SEARCH_KINDS={person:'People',place:'Places',study:'Studies',source:'Sources',finding:'Findings',question:'Research questions',page:'Pages',record:'Records'};
function siteSearch(){
 const form=$('form.site-search');if(!form)return;
 const input=$('input[name=q]',form);if(!input)return;
 // Only the enhanced search needs a live region and results panel. Keep
 // the ordinary GET form usable on its own on every static page.
 const panel=el('div',undefined,'site-search-panel'),results=el('ul',undefined,'site-search-results');
 const count=el('p',undefined,'site-search-count');
 count.setAttribute('aria-live','polite');results.id='site-search-results';results.hidden=true;
 panel.append(count,results);form.append(panel);
 const LIMIT=12,PAGE_SIZE=35;
 let scope='All',limit=LIMIT,offset=0,pending=false,acceptFirst=false,focusResult=0;
 const client=window.GenealogyReader.searchClient(display,()=>{
  pending=false;
  count.textContent='The site search could not be loaded. Press Enter to search the catalogue.';
 });
 const categories={All:[],People:['person'],Places:['place'],Records:['source','record'],Pages:['page','study','question','finding']};
 const filters=el('div',undefined,'search-scopes');filters.setAttribute('role','group');filters.setAttribute('aria-label','Search in');
 for(const label of Object.keys(categories)){
  const b=el('button',label);b.type='button';b.setAttribute('aria-pressed',String(scope===label));
  b.addEventListener('click',()=>{scope=label;offset=0;limit=scope==='All'?LIMIT:PAGE_SIZE;for(const other of filters.children)other.setAttribute('aria-pressed',String(other===b));input.focus();show();});
  filters.append(b);
 }
 const paging=el('nav',undefined,'search-paging');
 paging.setAttribute('aria-label','Search result pages');paging.hidden=true;
 const step=(label,by)=>{
  const button=el('button',label);button.type='button';
  button.onclick=()=>{offset+=by;show(true);};
  return button;
 };
 const previous=step('Previous',-PAGE_SIZE),next=step('Next',PAGE_SIZE);
 paging.append(previous,next);
 count.before(filters);results.after(paging);
 const hint=el('span','Use the down arrow to reach the results and Escape to close them.','sr-only');hint.id='site-search-hint';form.append(hint);input.setAttribute('aria-describedby',hint.id);input.setAttribute('aria-controls',results.id);
 const palette=el('dialog',undefined,'search-palette');
 const modal=typeof palette.showModal==='function';
 const top=el('div',undefined,'palette-top');
 const initial=input.placeholder;
 if(modal){
  palette.id='site-search-dialog';
  palette.setAttribute('aria-label','Site search');
  input.setAttribute('aria-haspopup','dialog');
  input.setAttribute('aria-label',$('label[for="site-search-input"]',form).textContent);
  const dismiss=el('button','Esc','palette-dismiss');
  dismiss.type='button';dismiss.setAttribute('aria-label','Close search (Esc)');dismiss.onclick=close;
  const icon=$('.nav-icon',form)?.cloneNode(true);
  if(icon)top.append(icon);
  top.append(dismiss);
  const footer=el('div',undefined,'search-footer');
  const nav=el('nav');nav.setAttribute('aria-label','Full search pages');
  const jump=(path,words)=>{const a=el('a',words);a.href=root+path;return a;};
  nav.append(jump('catalogue.html','Full people search ↗'),jump('records.html','Source records ↗'));
  footer.append(el('span','↑ ↓ to move · Enter to open · Esc to close'),nav);
  const start=el('div',undefined,'search-start');
  start.append(el('p','Type a name, place, record or profile ID.'),jump('catalogue.html','People'),' · ',
    jump('branches.html','Families and places'),' · ',jump('findings.html','Latest findings'),' · ',
    jump('research.html#open-questions','Open questions'));
  panel.append(start,footer);
  palette.append(top,panel);form.append(palette);readerDialog(palette,close);
 }
 // Keep the original input and GET form. Keyboard selection, pasting and an
 // Enter pressed before results arrive must work both here and on file URLs.
 function openSearch(){
  if(!modal||palette.open)return;
  const notebook=$('dialog.saved-people-panel[open]');
  if(notebook)notebook.dispatchEvent(new Event('cancel',{cancelable:true}));
  const a=input.selectionStart,b=input.selectionEnd;
  top.insertBefore(input,top.lastChild);
  input.placeholder='A name, a place, a connection…';
  palette.showModal();
  input.focus({preventScroll:true});
  input.setSelectionRange(a,b);
 }
 // ⌘K, Ctrl+K or / outside a text field opens the search.
 const mac=/Mac|iPhone|iPad/.test(navigator.platform||navigator.userAgent),key=el('kbd',mac?'⌘K':'Ctrl K','site-search-key');key.setAttribute('aria-hidden','true');input.after(key);input.setAttribute('aria-keyshortcuts','Meta+K Control+K /');
 document.addEventListener('keydown',e=>{
  const typing=e.target.closest?.('input,textarea,select,[contenteditable]');
  if(e.altKey||e.defaultPrevented||$('dialog[open]:not(.search-palette,.saved-people-panel)'))return;
  if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='k'||e.key==='/'&&!typing&&!e.metaKey&&!e.ctrlKey){
   e.preventDefault();openSearch();input.focus({preventScroll:true});input.select();
   if(results.hidden&&input.value.trim()&&!pending)show();
  }
 });
 function close(){
  resetResults();
  if(palette.open){
   palette.close();
   key.before(input);input.placeholder=initial;
   input.focus({preventScroll:true});
  }
 }
 const resetResults=()=>{
  client.cancel();pending=acceptFirst=false;focusResult=0;
  results.hidden=true;paging.hidden=true;results.replaceChildren();count.textContent='';
 };
 const links=()=>$$('a',results);
 function focusMatch(direction){
  const matches=$$('.site-search-group a',results);
  (matches.at(direction<0?-1:0)||links()[0])?.focus();
 }
 function line(e){
  // A place's name ends with its jurisdictions: the first part is shown as the title, the rest beneath it.
  if(e.k==='place'){const parts=String(e.t).split(',').map(x=>x.trim()).filter(Boolean);return[parts[0]||e.t,parts.slice(1).join(', ')];}
  const dated=/^\d{4}(-\d\d){0,2}$/.test(e.s||'');return[e.t,e.k==='study'&&dated?`Updated ${e.s}`:e.k==='finding'&&dated?`Recorded ${e.s}`:e.s||''];}
 function show(move=false){
  const text=input.value.trim();
  if(!/[\p{L}\p{N}]/u.test(text)){resetResults();return;}
  pending=true;acceptFirst=false;focusResult=move?1:0;
  results.hidden=true;paging.hidden=true;count.textContent='Searching…';
  client.query({text,kinds:categories[scope],limit,offset,mixed:scope==='All'});
 }
 function display({matches,total,partial,counts}){
  pending=false;
  if(offset&&offset>=total){offset=0;show();return;}
  const typed=input.value.trim();
  // The best matches, grouped by kind in the order their best match appears.
  const groups=new Map;for(const e of matches){if(!groups.has(e.k))groups.set(e.k,[]);groups.get(e.k).push(e);}
  const nodes=[];for(const [kind,rows] of groups){const group=el('li',undefined,'site-search-group'),label=el('p',SEARCH_KINDS[kind]||kind,'site-search-kind'),list=el('ul');label.id=`site-search-kind-${kind}`;list.setAttribute('aria-labelledby',label.id);
   for(const e of rows){const item=el('li'),a=el('a'),[title,sub]=line(e);a.href=root+e.u;a.append(el('span',title,'site-search-title'));if(sub)a.append(el('span',sub,'site-search-line'));item.append(a);list.append(item);}
   if(counts?.[kind])label.dataset.count=counts[kind].toLocaleString();
   group.append(label,list);nodes.push(group);}
  const more=el('li',undefined,'site-search-more'),all=el('a',`Search the people catalogue for “${typed}”`);all.href=`${root}catalogue.html?q=${encodeURIComponent(typed)}`;more.append(all);nodes.push(more);
  if(!total){
   const tips=el('li',undefined,'search-tips');
   tips.append(el('p','Try fewer words, another spelling, a place or a profile ID. The people catalogue also searches relatives and evidence.'));
   if(scope!=='All'){
    const broaden=el('button','Search all sections');broaden.type='button';
    broaden.onclick=()=>filters.firstElementChild.click();
    tips.append(broaden);
   }
   nodes.unshift(tips);
  }
  if(partial){
   const retry=el('button','Retry missing search files');
   retry.type='button';retry.onclick=()=>show(true);more.append(retry);
  }
  if(scope==='All'&&total>limit){
   const li=el('li',undefined,'search-next'),showMore=el('button','Show more matches');
   showMore.type='button';showMore.onclick=()=>{limit+=LIMIT;show(true);};li.append(showMore);nodes.push(li);
  }
  results.replaceChildren(...nodes);results.hidden=false;results.scrollTop=0;
  paging.hidden=scope==='All'||total<=PAGE_SIZE;
  previous.disabled=offset===0;next.disabled=offset+matches.length>=total;
  count.textContent=(partial?'Partial results. ':'')+(!total?'No titles match. Press Enter to search the people catalogue.':
   !paging.hidden?`${(offset+1).toLocaleString()}–${(offset+matches.length).toLocaleString()} of ${total.toLocaleString()} matches`:
   total>limit?`The best ${limit} of ${total.toLocaleString()} matches`:`${total} match${total===1?'':'es'}`);
  const first=$('.site-search-group a',results);
  if(acceptFirst){if(first)location.href=first.href;else form.requestSubmit();}
  else if(focusResult)focusMatch(focusResult);
  acceptFirst=false;focusResult=0;
 }
 input.addEventListener(modal?'click':'focus',()=>{
  openSearch();
  if(results.hidden&&input.value.trim()&&!pending)show();
 });
 input.addEventListener('input',()=>{openSearch();offset=0;limit=scope==='All'?LIMIT:PAGE_SIZE;show();});
 palette.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&!e.defaultPrevented){e.preventDefault();close();}
 });
 filters.addEventListener('keydown',e=>{if(e.key==='Escape'){e.preventDefault();input.focus();close();}});
 input.addEventListener('keydown',e=>{
  if(e.key==='Enter'&&modal&&!palette.open&&!input.value.trim()){e.preventDefault();openSearch();return;}
  if(pending&&e.key==='Enter'){e.preventDefault();acceptFirst=true;return;}
  if(['ArrowDown','ArrowUp'].includes(e.key)){
   const direction=e.key==='ArrowUp'?-1:1;
   if(pending){e.preventDefault();focusResult=direction;}
   else if(!results.hidden){e.preventDefault();focusMatch(direction);}
   else if(palette.open&&!input.value.trim()){
    e.preventDefault();$$('.search-start a',palette).at(direction<0?-1:0)?.focus();
   }
  }
  else if(e.key==='Escape'){if(palette.open||pending||!results.hidden){e.preventDefault();close();}else if(input.value){e.preventDefault();input.value='';}}
  // Enter opens the best match. With no match, submit to the catalogue.
  else if(e.key==='Enter'&&!results.hidden){const first=$('.site-search-group a',results);if(first){e.preventDefault();location.href=first.href;}}});
 palette.querySelector('.search-start')?.addEventListener('keydown',e=>{
  if(!['ArrowDown','ArrowUp'].includes(e.key))return;
  e.preventDefault();
  const options=$$('a',e.currentTarget),at=options.indexOf(e.target)+(e.key==='ArrowUp'?-1:1);
  (options[at]||input).focus();
 });
 results.addEventListener('keydown',e=>{const all=links(),at=all.indexOf(document.activeElement);if(at<0)return;
  if(e.key==='ArrowDown'){e.preventDefault();all[Math.min(at+1,all.length-1)].focus();}
  else if(e.key==='ArrowUp'){e.preventDefault();(at?all[at-1]:input).focus();}
  else if(e.key==='Home'||e.key==='End'){e.preventDefault();all[e.key==='Home'?0:all.length-1].focus();}
  else if(e.key==='Escape'){e.preventDefault();input.focus();close();}});
 // Closes when focus or a click goes elsewhere; a click on a result is inside the form.
 form.addEventListener('focusout',e=>{if(!palette.open&&e.relatedTarget&&!form.contains(e.relatedTarget))close();});
 document.addEventListener('pointerdown',e=>{if(!form.contains(e.target))close();});
}
// The places map opens framed on its places, through the map's own Fit places button; World zooms back out.
function mapFit(){$('#map-output [data-map-fit]')?.click();}
// Places page: a region menu and a place-or-surname search over every place, drawn as the same cards; the first LIMIT matches are shown.
// Regional pages remain available without JavaScript when the collection is too big for a single HTML page.
function placeAlphabet(records,routeFor){
 const target=$('[data-place-alphabet]');if(!target)return;
 const nav=el('nav',undefined,'place-letters');
 nav.setAttribute('aria-label','Browse places by letter');
 const groups=new Map();
 for(const s of records){
  const letter=Array.from(s.p.name)[0]?.toUpperCase()||'#';
  if(!groups.has(letter))groups.set(letter,[]);
  groups.get(letter).push(s);
 }
 const body=document.createDocumentFragment();body.append(nav);
 for(const [letter,group] of [...groups].sort((a,b)=>a[0].localeCompare(b[0]))){
  const section=el('section',undefined,'places-letter');
  section.id='places-'+(/^[A-Z]+$/.test(letter)?letter.toLowerCase():'group-'+nav.children.length);
  const jump=el('a',letter);jump.href='#'+section.id;nav.append(jump);
  const list=el('ul',undefined,'places-a-z-list');
  for(const s of group.sort((a,b)=>a.p.name.localeCompare(b.p.name))){
   const row=el('li'),url=routeFor(s.p.id),n=s.people.size;
   const title=el(url?'a':'span',s.p.name);if(url)title.href=url;
   row.append(title,el('small',s.region+' · '+n.toLocaleString()+(n===1?' person':' people')));list.append(row);
  }
  section.append(el('h3',letter),list);body.append(section);
 }
 target.replaceChildren(body);
 if(location.hash.startsWith('#places-'))document.getElementById(location.hash.slice(1))?.scrollIntoView?.();
}
function placeCards(){
 const host=$('[data-place-filter]'),listing=$('[data-place-cards]'),status=$('#place-count');if(!host||!listing||!status||!places.length)return;
 const linked=new Map(window.GENEALOGY_PLACE_RECORDS||[]),byRecord=linked.size>0;
 const LIMIT=byRecord?200:100,unplaced=host.dataset.unplaced||'',initial=status.textContent,routes={...(data.site?.place_urls||{}),...(data.site?.place_routes||{})};
 // A place's region is the last part of its name as recorded, as the page groups it.
 const regionOf=p=>p.region?String(p.region).trim():regionOfPlace(p,unplaced);
 // As the cards count them: an event's people are its participants and anyone listing it among their own events.
 const at=new Map(places.map(p=>[p.id,{p,region:regionOf(p),events:0,people:new Set,years:[]}]));
 for(const [pid,evs] of eventsByPerson){if(!personBy.has(pid))continue;for(const e of evs.values())at.get(e.place_id)?.people.add(pid);}
 for(const e of events){const s=at.get(e.place_id);if(!s)continue;s.events++;const y=year(e.date);if(y!==null)s.years.push(y);}
 const records=[...at.values()].map(s=>{
  const counts=new Map;
  s.refs=linked.get(s.p.id);
  // Count distinct people per surname. A person may use both a birth name
  // and a married name, or be mentioned only in an associated record.
  s.otherNames=new Set();
  for(const pid of new Set([...s.people,...(s.refs?.people||[])])){
   const person=personBy.get(pid),primary=canonical(surnameOf(person));
   const names=new Set((person?.names||[]).map(n=>canonical(n.surname)).filter(Boolean));
   for(const n of names){
    if(n!==primary)s.otherNames.add(n);
    counts.set(n,(counts.get(n)||0)+1);
   }
  }
  s.surnames=[...counts].sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0])).map(([n])=>n);s.first=s.years.reduce((m,y)=>Math.min(m,y),Infinity);s.last=s.years.reduce((m,y)=>Math.max(m,y),-Infinity);
  s.text=fold([s.p.name,s.region,...s.surnames].join(' '));return s;})
  .sort((a,b)=>b.people.size-a.people.size||b.events-a.events||String(a.p.name).localeCompare(String(b.p.name))||a.p.id.localeCompare(b.p.id));
 const routeFor=id=>routes[id]&&(window.GENEALOGY_SITE_DATA?root+routes[id]:routes[id]);
 placeAlphabet(records,routeFor);
 const counts=new Map;records.forEach(s=>counts.set(s.region,(counts.get(s.region)||0)+1));
 const order=[...counts].sort((a,b)=>(a[0]===unplaced)-(b[0]===unplaced)||b[1]-a[1]||a[0].localeCompare(b[0]));
 const search=el('input'),region=select([['','Any region'],...order.map(([r,n])=>[r,`${r} (${n.toLocaleString()})`])]);search.type='search';search.placeholder='Place name or surname';
 search.id='place-query';region.id='place-region';
 const bar=el('div',undefined,'toolbar place-filters'),query=field('Find a place',search);query.className='grow';bar.append(query);if(order.length>1)bar.append(field('Region',region));host.append(bar);
 const orderBy=byRecord?[['','Most records'],['people','Most people']]:[['','Most people']];
 const earliest=el('input'),latest=el('input'),sort=select([...orderBy,['az','Places A–Z'],['early','Earliest event'],['events','Most events']]);
 earliest.id='place-from';latest.id='place-to';
 const dates=byRecord?[['','Overlapping period'],['record','Record in range'],['period','Event period']]:[['','Overlapping period']];
 const dateMode=select([...dates,['event','Event in range']]);
 for(const n of [earliest,latest]){n.type='number';n.min='1';n.max='9999';}
 const reset=el('button','Clear filters'),more=el('button','Show more places');
 reset.type=more.type='button';more.hidden=true;
 bar.append(field('From year',earliest),field('To year',latest),field('Years to include',dateMode),field('Place order',sort),reset);
 const results=el('ul',undefined,'place-cards');results.id='place-results';results.setAttribute('aria-label','Matching places');results.hidden=true;listing.before(results);
 results.after(more);
 const pill=(n,alternate)=>{
  const a=el('a',n,'pill');
  a.href=`${root}catalogue.html?${alternate?'q':'surname'}=${encodeURIComponent(n)}`;
  return a;
 };
 function card(s){const li=el('li',undefined,'place-card'),h=el('h3'),url=routeFor(s.p.id);if(url){const a=el('a',s.p.name);a.href=url;h.append(a);}else h.append(s.p.name);
  const facts=s.region!==unplaced?[s.region]:[],n=s.people.size,lo=s.first,hi=s.last;
  if(s.events)facts.push(`${n.toLocaleString()} ${n===1?'person':'people'}`,`${s.events.toLocaleString()} event${s.events===1?'':'s'}`,...(s.years.length?[lo===hi?`${lo}`:`${lo}–${hi}`]:[]));else facts.push('No public events recorded');
  li.append(h);
  if(s.refs){
   const {count,years,people}=s.refs;
   const sources=el('a',count.toLocaleString()+(count===1?' record':' records'));
   sources.href=root+'records.html?place_id='+encodeURIComponent(s.p.id);
   const time=years.length?years[0]===years.at(-1)?years[0]:years[0]+'–'+years.at(-1):'Undated';
   const line=el('p',undefined,'place-records');
   line.append(sources,' · '+people.length.toLocaleString()+(people.length===1?' person':' people')+' · '+time);
   li.append(line);
  }
  li.append(el('p',facts.join(' · '),'place-facts'));
  if(s.surnames.length){const p=el('p',undefined,'place-surnames');p.append(el('span','Surnames: ','sr-only'),...s.surnames.slice(0,5).map(n=>pill(n,s.otherNames.has(n))));if(s.surnames.length>5)p.append(el('span',`and ${(s.surnames.length-5).toLocaleString()} more`,'meta'));li.append(p);}
  const located=typeof s.p.latitude==='number'&&typeof s.p.longitude==='number';let where=located?`${s.p.latitude}, ${s.p.longitude}`:'Coordinates not supplied';if(located&&s.p.precision)where+=s.p.precision!=='exact'?` · located to ${s.p.precision} level`:' · exact location';
  li.append(el('p',where,'meta'));return li;}
 let shown=LIMIT;
 function render(){
  const words=fold(search.value).trim().split(/\s+/).filter(Boolean),r=region.value;
  const lo=earliest.value? +earliest.value:0,hi=latest.value? +latest.value:Infinity;
  const dated=Boolean(earliest.value||latest.value);
  more.hidden=true;
  const plain=!words.length&&!r&&!dated&&!sort.value;
  const target=location.hash&&document.getElementById(location.hash.slice(1));
  if(plain&&(!byRecord||(target&&listing.contains(target)))){
   results.hidden=true;results.replaceChildren();listing.hidden=false;status.textContent=initial;return;
  }
  function dateMatch(s){
   const dates=s.refs?.years||[];
   if(dateMode.value==='record')return dates.some(y=>y>=lo&&y<=hi);
   if(dateMode.value==='event')return s.years.some(y=>y>=lo&&y<=hi);
   if(!dateMode.value&&dates.length)return dates[0]<=hi&&dates.at(-1)>=lo;
   return s.first<=hi&&s.last>=lo;
  }
  const found=lo>hi?[]:records.filter(s=>(!r||s.region===r)&&words.every(w=>s.text.includes(w))&&(!dated||dateMatch(s)));
  if(!sort.value&&byRecord)found.sort((a,b)=>
   (b.refs?.count||0)-(a.refs?.count||0)||a.p.name.localeCompare(b.p.name));
  if(sort.value==='az')found.sort((a,b)=>a.p.name.localeCompare(b.p.name));
  if(sort.value==='events')found.sort((a,b)=>b.events-a.events);
  if(sort.value==='early')found.sort((a,b)=>a.first-b.first);
  results.replaceChildren(...found.slice(0,shown).map(card));results.hidden=!found.length;listing.hidden=true;
  more.hidden=found.length<=shown;
  const total=plain?records.length.toLocaleString()+(records.length===1?' place':' places'):
   `${found.length.toLocaleString()} of ${records.length.toLocaleString()} places`;
  const period=dateMode.value==='record'?'at least one record in range':dateMode.value==='event'?'at least one event in range':
   dateMode.value==='period'?'event periods overlap the range':byRecord?'record periods overlap the range, using event dates where no record is dated':'recorded periods overlap the range';
  status.textContent=lo>hi?'The start year is later than the end year.':`${total}${found.length>shown?` · first ${shown} shown`:''}`+
   (dated?' · '+period+' · totals cover all years':'');
 }
 const params=new URLSearchParams(location.search);
 const controls=[['q',search],['region',region],['from',earliest],['to',latest],['dateMode',dateMode],['placeOrder',sort]];
 const update=()=>{shown=LIMIT;render();keepAddress(controls.map(([k,el])=>[k,el.value.trim()]));};
 for(const [k,el] of controls){
  if(params.has(k))el.value=params.get(k);
  if(el.tagName==='SELECT'&&el.selectedIndex<0)el.selectedIndex=0;
  el.addEventListener(el.tagName==='SELECT'?'change':'input',update);
 }
 reset.onclick=()=>{for(const [,el] of controls)el.value='';update();search.focus();};
 more.onclick=()=>{const before=shown;shown+=LIMIT;render();results.children[before]?.querySelector('a')?.focus();};
 if(byRecord)window.addEventListener('hashchange',()=>{
  const target=document.getElementById(location.hash.slice(1));
  if(!target||!listing.contains(target))return;
  for(const [,input] of controls)input.value='';
  update();
  target.scrollIntoView({block:'start'});
 });
 render();
}
// A place's event table sorts by year, earliest or latest first; events without a year stay at the end.
function placeEvents(){
 for(const table of $$('table[data-place-events]')){const th=$('th[aria-sort]',table),body=table.tBodies[0];if(!th||!body)continue;
  const rows=[...body.rows],index=new Map(rows.map((r,i)=>[r,i])),y=r=>r.dataset.year?Number(r.dataset.year):null,button=el('button',th.textContent,'sort-button'),arrow=el('span',' ↑');arrow.setAttribute('aria-hidden','true');button.append(arrow);th.replaceChildren(button);
  button.addEventListener('click',()=>{const asc=th.getAttribute('aria-sort')!=='ascending';th.setAttribute('aria-sort',asc?'ascending':'descending');arrow.textContent=asc?' ↑':' ↓';
   body.append(...[...rows].sort((a,b)=>{const ya=y(a),yb=y(b);return (ya===null)-(yb===null)||(ya===null?0:asc?ya-yb:yb-ya)||index.get(a)-index.get(b);}));});}
}
// Records: one row per public citation. The compact index loads as a script on the records page (so file:// works too);
// search, filters, sort and pages then cover every record, and the page address keeps them (?q=&type=&year_from=&year_to=&evidence=&sort=).
function records(){
 const host=$('[data-records]'),form=$('[data-records-filters]'),bar=$('[data-records-bar]'),tbody=host&&$('tbody',host);if(!tbody||!form||!bar)return;
 const ready=()=>{const index=window.GENEALOGY_RECORDS_INDEX;if(index&&Array.isArray(index.rows))start(index);};
 if(window.GENEALOGY_RECORDS_INDEX){ready();return;}
 const script=document.createElement('script');script.src=root+'data/records-index.js';script.async=true;script.addEventListener('load',ready);document.head.append(script);
 async function start(index){
  const selection=await window.GenealogyReader.readSelection();
  const types=index.types||{},size=50,shown=3;let page=0;
  const rows=index.rows.map((r,i)=>({...r,i,who:norm(r.p?.[0]?.[0]||''),kind:types[r.k]||r.k||'',h:fold([r.y,r.d,r.q,...(r.p||[]).map(p=>p[0]),types[r.k],r.l?.[0],r.s,r.c,r.a,r.title].filter(v=>v!=null).join(' '))}));
  const f=form.elements,controls=[['q',f.q],['type',f.type],['year_from',f.year_from],['year_to',f.year_to],['evidence',f.evidence],['sort',$('[data-records-sort]',bar)]];
  const facets=window.GENEALOGY_RECORD_FACETS||{};
  const extra=[];
  const placeText=el('input');placeText.type='search';placeText.name='place';placeText.placeholder='Town, parish or region';
  $('.toolbar',form).append(field('Recorded place',placeText));controls.push(['place',placeText]);
  const citation=select([['','All citations'],['explicit','Cited in research'],['candidate','Claim still open'],
    ['unresolved','No person linked'],['maintained_reading','Transcription available'],['unattached','Unattached']]);
  citation.name='citation';$('.toolbar',form).append(field('Citation status',citation));controls.push(['citation',citation]);
  for(const [i,label,key] of [[0,'Country or region','region'],[1,'Source quality','quality']]){
   const values=[...new Set(rows.map(r=>facets[r.u]?.[i]).filter(Boolean))].sort();
   if(!values.length)continue;
   const menu=select([['','All'],...values.map(v=>[v,v])]);menu.name=key;
   $('.toolbar',form).append(field(label,menu));controls.push([key,menu]);extra.push([menu,i]);
  }
  const placeID=el('input');placeID.type='hidden';controls.push(['place_id',placeID]);
  const placeNote=el('strong','Showing records linked to the selected place.','active-person');
  if(!selection?.place && new URLSearchParams(location.search).has('place_id'))form.prepend(placeNote);
  const c=Object.fromEntries(controls),count=$('[data-records-count]',bar),clear=$('[data-records-clear]',form);
  const link=(label,url)=>{const a=el('a',label);a.href=root+url;return a;};
  const cell=(label,...nodes)=>{const td=el('td');td.dataset.label=label;td.append(...nodes);return td;};
  const rowFor=r=>{const tr=el('tr'),who=[];(r.p||[]).forEach(([n,u],j)=>{if(j)who.push(', ');who.push(link(n,u),peek('person',u,n));});if(r.n>shown)who.push(' ',el('span',`+${(r.n-shown).toLocaleString()} more`,'meta'));
   let evidence;if(r.e){const a=link(r.e[0],'evidence.html#'+r.e[1]);a.className='badge evidence-badge';evidence=[a];if(r.e[2])evidence.push(' ',el('span','challenges the claim','meta'));}else evidence=[el('span','Not yet assessed','meta')];
   const details=[link(r.s+(r.c?` (${r.c})`:''),r.u)];if(r.a)details.push(el('p',r.a,'records-abstract'));
   if(r.title)details.push(el('p',r.title));
   if(facets[r.u]?.[4]){const read=link('Read record',facets[r.u][4]);read.className='read-record';details.push(read,peek('record',facets[r.u][4],r.title||r.s));}
   tr.append(cell('Year',String(r.d||r.y||'Undated')),cell('People',...(who.length?who:['—'])),cell('Record type',r.kind),cell('Place',r.l?link(r.l[0],r.l[1]):'—'),cell('Evidence',...evidence),cell('Details',...details));return tr;};
  // Undated records stay last whichever way the years run; ties keep the page's own order.
  const by={year:(a,b)=>(a.y??Infinity)-(b.y??Infinity),'year-desc':(a,b)=>(a.y==null)-(b.y==null)||(b.y??0)-(a.y??0),person:(a,b)=>(!a.who)-(!b.who)||a.who.localeCompare(b.who),type:(a,b)=>a.kind.localeCompare(b.kind)};
  const pager=el('div',undefined,'pagination'),info=el('span'),buttons=el('div'),prev=el('button','← Previous'),next=el('button','Next →');prev.type=next.type='button';buttons.append(prev,next);pager.append(info,buttons);host.after(pager);
  function render(){const words=fold(c.q.value).trim().split(/\s+/).filter(Boolean),lo=c.year_from.value?Number(c.year_from.value):null,hi=c.year_to.value?Number(c.year_to.value):null,e=c.evidence.value;
   selection?.update({from:c.year_from.value,to:c.year_to.value,country:c.region?.value});
   placeNote.hidden=!placeID.value;
   const loc=fold(placeText.value).trim().split(/\s+/).filter(Boolean);
   window.GenealogyReader.filterReferences?.(words,loc,lo,hi,selection,placeID.value);
   const found=rows.filter(r=>{
    const f=facets[r.u]||[];
    if(loc.length&&!(f[7]||[r.l?.[0]]).some(p=>loc.every(t=>fold(p).includes(t))))return false;
    if(citation.value&&!(citation.value==='unattached'?f[2]==='Unattached':f[6]?.includes(citation.value)))return false;
    const dated=lo!==null&&lo===hi&&r.ys?.includes(lo)||r.y!=null&&(lo===null||r.y>=lo)&&(hi===null||r.y<=hi);
    return (!placeID.value||facets[r.u]?.[5]?.includes(placeID.value))&&(!selection||selection.matches(f[3],f[5]||[]))&&extra.every(([menu,i])=>!menu.value||facets[r.u]?.[i]===menu.value)&&words.every(w=>r.h.includes(w))&&(!c.type.value||r.k===c.type.value)&&(lo===null&&hi===null||dated)&&(!e||(e==='assessed')===!!r.e);});
   const order=by[c.sort.value]||by.year;found.sort((a,b)=>order(a,b)||a.i-b.i);
   const pages=Math.max(1,Math.ceil(found.length/size));page=Math.min(page,pages-1);const first=page*size,current=found.slice(first,first+size);
   tbody.replaceChildren(...current.map(rowFor));host.hidden=!found.length;
   count.textContent=!found.length?`No records match these filters (of ${rows.length.toLocaleString()} cited records).`:`${(first+1).toLocaleString()}–${(first+current.length).toLocaleString()} of ${found.length.toLocaleString()} ${found.length===rows.length?'cited records':`matching records (of ${rows.length.toLocaleString()})`}`;
   pager.hidden=pages<2;info.textContent=`Page ${page+1} of ${pages}`;prev.disabled=page===0;next.disabled=page===pages-1;}
  const defaults=new Map(controls.map(([,n])=>[n,n.value]));
  const put=(n,v)=>{if(n.tagName!=='SELECT'||[...n.options].some(o=>o.value===v))n.value=v;};
  const params=new URLSearchParams(location.search);
  if(selection?.alias)params.delete(selection.alias);
  const aliases={category:'type',from:'year_from',to:'year_to',country:'region',location:'place'};
  for(const [k,key] of Object.entries(aliases))if(params.has(k)&&!params.has(key))params.set(key,params.get(k));
  for(const [key,n] of controls){
   let v=params.get(key);if(v===null)continue;
   if(key==='sort')v=({'date-asc':'year','date-desc':'year-desc',name:'person'})[v]||v;
   if(key==='citation')v=({'Cited in research':'explicit',Unattached:'unattached'})[v]||v;
   if(key==='type')v=Object.keys(types).find(k=>fold(types[k])===fold(v))||v;
   if(n.tagName==='SELECT')v=[...n.options].find(o=>fold(o.value).replaceAll('_',' ')===fold(v).replaceAll('_',' '))?.value||v;
   put(n,v);
  }
  if(/^\d+$/.test(params.get('page')))page=Math.max(0,Number(params.get('page'))-1);
  const idle=()=>!selection?.members&&controls.every(([key,n])=>key==='sort'||n.value.trim()===defaults.get(n));
  const keep=()=>{clear.hidden=idle();try{const u=new URL(location.href);
   for(const k of [...Object.keys(aliases),'page'])u.searchParams.delete(k);
   controls.forEach(([key])=>u.searchParams.delete(key));
   if(selection?.alias)u.searchParams.set('placeGroup',selection.place);
   for(const [key,n] of controls){if(n.value.trim()!==''&&n.value!==defaults.get(n))u.searchParams.append(key,n.value);}
   if(page>0)u.searchParams.set('page',String(page+1));if(u.href!==location.href)history.replaceState(history.state,'',u.href);}catch(_){/* file:// pages may refuse a new address; the filters still work */}};
  const changed=()=>{page=0;render();keep();};
  controls.forEach(([,n])=>n.addEventListener(n.tagName==='INPUT'?'input':'change',changed));
  form.addEventListener('submit',ev=>ev.preventDefault());
  if(selection)selection.onchange=changed;
  clear.addEventListener('click',()=>{selection?.clear();controls.forEach(([key,n])=>{if(key!=='sort')n.value=defaults.get(n);});changed();c.q.focus();});
  prev.addEventListener('click',()=>{page--;render();keep();});next.addEventListener('click',()=>{page++;render();keep();});
  form.hidden=bar.hidden=false;$('[data-records-static]')?.setAttribute('hidden','');$('[data-records-pages]')?.setAttribute('hidden','');
  clear.hidden=idle();render();keep();
 }
}
// After tree, comparison and connections, which fill and preselect these menus.
// The form pages' boxes suggest the first two public people as examples.
function personPickers(){const ex=i=>({hide:true,...(people[i]?{placeholder:`e.g. ${name(people[i])}`}:{})});for(const [menu,label,opts] of [['#tree-root','Find a person to explore from',{hide:true,placeholder:'Search within the family tree'}],['[data-compare-a]','Find the first person',ex(0)],['[data-compare-b]','Find the second person',ex(1)],['[data-connection-a]','Find the first person',ex(0)],['[data-connection-b]','Find the second person',ex(1)]])picker($(menu),label,opts);}
// Latest findings: filter the table by words, type, status, person, study and place. Every filter is in the address
// (?q=&kind=&status=&person=&study=&place=&order=), so the "Findings by study" and "by place" links open a filtered view.
// A long log's page holds only the newest findings; it then loads data/findings-index.js, so a filter searches them all.
const FINDINGS_SHOWN=100;
function findingsTable(){
 const host=$('[data-findings]'),table=host&&$('table',host),rows=host?$$('tr.finding-entry',host):[];if(!table||!rows.length)return;
 const ids=v=>{try{const a=JSON.parse(v||'[]');return Array.isArray(a)?a.map(String):[];}catch(_){return[];}};
 // Names from the shared data where the page loads it (findings.html), else from the page's own links (an archive page).
 const studyTitle=new Map(list('studies').map(s=>[s.id,s.title])),seen=new Map;
 $$('[data-ref-id]',host).forEach(n=>{if(!seen.has(n.dataset.refId))seen.set(n.dataset.refId,n.textContent.trim());});
 const label=id=>personBy.has(id)?name(personBy.get(id)):studyTitle.get(id)||placeBy.get(id)?.name||seen.get(id)||id;
 // As site.py words them: finding_kind() and labels.status_label().
 const kindLabel=k=>{const s=String(k).replace(/[-_]/g,' ');return s.charAt(0).toUpperCase()+s.slice(1).toLowerCase();};
 const statusLabel=s=>STUDY_STATUS[String(s).toLowerCase()]||s;
 const byId=new Map(rows.map(r=>[r.dataset.findingId,r]));
 const changeLabels={'relationship-certain':'Relationships newly documented','father-certain':'Fathers newly documented',
  'relationship-ungraded':'Unassessed links raised to documented','first-assessment':'First assessment',
  'first-father':'First father assessment',reassessed:'Reassessed'};
 const isChange=k=>Object.hasOwn(changeLabels,k);
 let records=rows.map((row,n)=>({id:row.dataset.findingId||'',n,d:row.dataset.recordedOn||'',k:row.dataset.kind||'',s:row.dataset.status||'',p:ids(row.dataset.people),t:ids(row.dataset.studies),g:ids(row.dataset.places),v:JSON.parse(row.dataset.changes||'{}'),row,page:row,text:null}));
 const textOf=r=>r.text??(r.text=fold([r.d,r.page?.textContent||'',r.e?[r.e.c,r.e.x,r.e.b].join(' '):'',r.k?kindLabel(r.k):'',...[...r.p,...r.t,...r.g].map(label)].join(' ')));
 const search=el('input');search.type='search';search.placeholder='Words in a finding, a name or a place';
 const menus={kind:select([['','All types']]),status:select([['','All statuses']]),person:select([['','Everyone']]),study:select([['','All studies']]),place:select([['','All places']])};
 const order=select([['newest','Newest first'],['oldest','Oldest first']]);
 const words={kind:kindLabel,status:s=>isChange(s)?changeLabels[s]:statusLabel(s),person:label,study:label,place:label};
 const titles={kind:'Finding type',status:'Status',person:'Person',study:'Family or place study',place:'Place'};
 const bar=el('div',undefined,'toolbar findings-filters'),query=field('Search findings',search);query.className='grow';bar.append(query);
 const holders={};for(const key of Object.keys(menus)){holders[key]=field(titles[key],menus[key]);bar.append(holders[key]);}
 const clear=el('button','Reset');clear.type='button';bar.append(field('Order',order),clear);
 const summary=$('[data-findings-summary]'),count=summary&&$('.result-count',summary);
 const tools=summary?.matches('.subject-findings')?el('details',undefined,'subject-tools'):null;
 if(tools){tools.append(el('summary','Search, filter and export findings'),bar);summary.after(tools);}
 else (summary||host).before(bar);
 const status=el('p',undefined,'result-count findings-match');status.setAttribute('role','status');if(count)count.after(status);else host.before(status);
 const results=el('tbody',undefined,'findings-results');results.hidden=true;table.append(results);
 // The month list leads to the month groups, which a filtered view hides, so it goes with them.
 const months=$('[data-findings-months]');
 const groups=$$('tbody',table).filter(t=>t!==results),placed=rows.map(row=>[row,row.parentElement]);
 // Values from the address wait here until the menus that offer them are filled.
 const pending={},params=new URLSearchParams(location.search);
 if(params.has('type')&&!params.has('kind'))params.set('kind',params.get('type'));
 let page=Math.max(0,(Number.parseInt(params.get('resultPage'),10)||1)-1);
 const pages=window.GenealogyReader.pager('Matching findings',n=>{page=n;render();keep();status.focus();});
 status.tabIndex=-1;host.after(pages.element);
 const exportButton=el('button','Export findings');exportButton.type='button';bar.append(exportButton);
 let matches=[];
 exportButton.onclick=()=>{
  const items=matches.map(r=>({id:r.id,date:r.d,kind:r.k,status:r.s,people:r.p,studies:r.t,places:r.g,changes:r.v,
   conclusion:r.e?.c||$('.finding-conclusion',r.page).textContent.trim(),
   url:r.e?.u||$('.finding-conclusion a',r.page).getAttribute('href')}));
  window.GenealogyReader.download('matching-findings.json',JSON.stringify(items,null,2)+'\n');
 };
 for(const key of Object.keys(menus)){const v=params.get(key);if(v)pending[key]=v;}
 if(params.get('q'))search.value=params.get('q');if(params.get('order')==='oldest')order.value='oldest';
 function fill(){
  const counts=Object.fromEntries(Object.keys(menus).map(k=>[k,new Map]));
  const add=(key,v)=>{if(v)counts[key].set(v,(counts[key].get(v)||0)+1);};
  for(const r of records){add('kind',r.k);add('status',r.s);
   for(const key of Object.keys(r.v))if(isChange(key))add('status',key);
   r.p.forEach(v=>add('person',v));r.t.forEach(v=>add('study',v));r.g.forEach(v=>add('place',v));}
  for(const [key,menu] of Object.entries(menus)){
   const keep=pending[key]??menu.value;delete pending[key];if(keep&&!counts[key].has(keep))counts[key].set(keep,0);
   const items=[...counts[key]].map(([v,n])=>[v,words[key](v),n]).sort((a,b)=>String(a[1]).localeCompare(String(b[1]))||a[0].localeCompare(b[0]));
   menu.replaceChildren(menu.options[0],...items.map(([v,t,n])=>option(v,`${t} (${n.toLocaleString()})`)));menu.value=keep||'';holders[key].hidden=!items.length;}
 }
 const idle=()=>!search.value.trim()&&Object.values(menus).every(m=>!m.value)&&order.value==='newest';
 const restore=()=>{for(const [row,parent] of placed)parent.append(row);};
 const cell=(label,...nodes)=>{const td=el('td');td.dataset.label=label;td.append(...nodes);return td;};
 const anchor=(href,text,cls)=>{const a=el('a',text,cls);a.href=href;return a;};
 // A finding not on this page, from the index: its row links to the page that shows its records and changes.
 function build(e){
  const tr=el('tr',undefined,'finding-entry');tr.dataset.findingId=e.i;
  const date=e.d?el('time',showDate(e.d)):document.createTextNode('Undated');if(e.d)date.dateTime=e.d;
  const what=el('p',undefined,'finding-conclusion');what.append(anchor(root+e.u,e.c));const finding=[what],assessment=[];
  if(e.x){const p=el('p',undefined,'finding-limitations');p.append(el('strong','Limits:'),` ${e.x}`);assessment.push(p);}
  let named=el('span','None named','meta');if(e.p?.length){named=el('ul',undefined,'finding-people');for(const id of e.p){const li=el('li');li.append(linkTo(id,label(id)));named.append(li);}}
  // The same badge system as the page's own rows: family from the guide anchor, glyph for evidence strength only.
  const famOf=a=>{const [kind,...rest]=String(a).split('-'),v=rest.join('-');return a==='confidence-tree-link'?'unassessed':kind==='confidence'?FAMILY[v]||'unassessed':kind==='grade'?FAMILY[data.site?.grade_confidence?.[v]]||'unassessed':kind==='status'?FAMILY[v]||'status':'status';};
  if(e.b){const a=badgeEl(e.b,e.a||'',famOf(e.a||''));if(e.s)a.dataset.status=e.s;assessment.unshift(a);}
  if(!assessment.length)assessment.push(el('span','Not assessed','meta'));
  if(e.k){const k=badgeEl(kindLabel(e.k),'finding-kind','kind');k.classList.add('finding-kind');k.dataset.kind=e.k;finding.unshift(k);}
  const status=cell('Finding assessment',...assessment);status.className='finding-status';
  tr.append(cell('Found',date),cell('People',named),cell('Finding',...finding),status,cell('Evidence',anchor(root+e.u,'On the finding’s page')));
  return tr;}
 let loaded=false,loading=false;const index=host.dataset.index,total=Number(host.dataset.total||0);
 function render(){
  restore();
  matches=records;exportButton.disabled=!!index&&total>rows.length&&!loaded;pages.update(0,0);
  if(idle()){results.hidden=true;results.replaceChildren();groups.forEach(g=>g.hidden=false);status.textContent='';if(count)count.hidden=false;if(months)months.hidden=false;return;}
  const q=fold(search.value).trim().split(/\s+/).filter(Boolean),[k,s,p,t,g]=['kind','status','person','study','place'].map(key=>menus[key].value);
  const found=records.filter(r=>(!k||r.k===k)&&(!s||r.s===s||(isChange(s)&&r.v[s]))&&(!p||r.p.includes(p))&&(!t||r.t.includes(t))&&(!g||r.g.includes(g))&&q.every(w=>textOf(r).includes(w)));
  // Newest first as the page lists them (date, then id); undated findings last, in page order, either way.
  const dir=order.value==='oldest'?-1:1;found.sort((a,b)=>a.d&&b.d?dir*(b.d.localeCompare(a.d)||b.id.localeCompare(a.id)):a.d?-1:b.d?1:a.n-b.n);
  const countPages=Math.ceil(found.length/FINDINGS_SHOWN);
  if(loaded||!index||total<=rows.length)page=Math.min(page,Math.max(0,countPages-1));
  matches=found;exportButton.disabled=exportButton.disabled||!found.length;
  const offset=page*FINDINGS_SHOWN;
  pages.update(page,countPages);
  const shown=found.slice(offset,offset+FINDINGS_SHOWN);
  if(shown.length)results.replaceChildren(...shown.map(r=>r.row||(r.row=build(r.e))));
  else{const tr=el('tr'),td=el('td','No findings match these filters.','empty-state');td.colSpan=5;tr.append(td);results.replaceChildren(tr);}
  groups.forEach(g=>g.hidden=true);results.hidden=false;if(count)count.hidden=true;if(months)months.hidden=true;
  const all=loaded?'findings':total>rows.length?'findings on this page':'findings';
  status.textContent=`${found.length.toLocaleString()} of ${records.length.toLocaleString()} ${all} match`+(found.length>shown.length?`. Showing ${offset+1}–${offset+shown.length}.`:'.')+
   (isChange(s)?' '+found.reduce((n,r)=>n+(r.v[s]||0),0).toLocaleString()+' recorded changes.':'')+(loading?' Loading every finding…':'');}
 const keep=()=>{clear.hidden=idle();try{const u=new URL(location.href);for(const key of ['q','type',...Object.keys(menus),'order','resultPage'])u.searchParams.delete(key);
  if(page)u.searchParams.set('resultPage',String(page+1));
  if(search.value.trim())u.searchParams.set('q',search.value);for(const [key,m] of Object.entries(menus))if(m.value)u.searchParams.set(key,m.value);if(order.value!=='newest')u.searchParams.set('order',order.value);
  if(u.href!==location.href)history.replaceState(history.state,'',u.href);}catch(_){/* file:// pages may refuse a new address; the filters still work */}};
 const changed=()=>{page=0;render();keep();};
 search.addEventListener('input',changed);[...Object.values(menus),order].forEach(m=>m.addEventListener('change',changed));
 clear.addEventListener('click',()=>{search.value='';Object.values(menus).forEach(m=>m.value='');order.value='newest';changed();search.focus();});
 fill();render();clear.hidden=idle();if(tools)tools.open=!idle();
 if(index&&total>rows.length){
  const ready=()=>{const all=window.GENEALOGY_FINDINGS;loading=false;if(!Array.isArray(all)){render();return;}
   records=all.filter(e=>e&&e.i&&e.u).map((e,n)=>({id:e.i,n,d:e.d||'',k:e.k||'',s:e.s||'',p:e.p||[],t:e.t||[],g:e.g||[],v:e.v||{},e,row:byId.get(e.i)||null,page:byId.get(e.i)||null,text:null}));
   loaded=true;fill();render();};
  if(window.GENEALOGY_FINDINGS)ready();else{loading=true;const script=document.createElement('script');script.src=index;script.async=true;script.addEventListener('load',ready);
   script.addEventListener('error',()=>{loading=false;script.remove();render();});document.head.append(script);if(!idle())render();}}
}
// A link into a closed <details> (a claim row on research.html) opens it; browsers that do not do so themselves still show the target.
function openTargets(){
 const open=()=>{
  if(location.hash.length<2)return;
  let key;
  try {key=decodeURIComponent(location.hash.slice(1));}catch(_){return;}
  const target=document.getElementById(key);
  let opened=false;
  for(let n=target;n;n=n.parentElement){
   if(n.tagName==='DETAILS'&&!n.open){n.open=true;opened=true;}
  }
  if(opened)target.scrollIntoView();
 };
 open();
 window.addEventListener('hashchange',open);
}
// A bookmark's edition affects presentation only. It must not displace a
// project's opening filters or prevent a saved view from being recognised.
function catalogueQuery(search){
 const params=new URLSearchParams(search);
 params.delete('edition');
 return params;
}
// The sidebar's saved catalogue views ([[catalogue.views]]): on the catalogue, the one whose query the address carries (in any order) is the current page.
// The address changes as filters change, so it is read again after each interaction.
function catalogueViews(){
 const links=$$('[data-catalogue-view]'),home=links.length?$('a[href$="catalogue.html"][aria-current="page"]',links[0].closest('ul')):null;if(!home)return;
 const pairs=q=>[...catalogueQuery(q)].map(p=>JSON.stringify(p)).sort().join('&');
 const mark=()=>{const here=pairs(location.search),current=links.find(a=>pairs(a.dataset.catalogueView)===here);for(const a of links){if(a===current)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');}
  if(current)home.removeAttribute('aria-current');else home.setAttribute('aria-current','page');};
 mark();for(const type of ['input','change','click','keydown','submit'])document.addEventListener(type,()=>setTimeout(mark));window.addEventListener('popstate',mark);
}
if(portable){
 // In the downloaded file, person links select the family here. Keep
 // contextual labels readable without links to absent library pages.
 const offlineLinks=new MutationObserver(entries=>{
  const inspect=a=>{
   const href=a.getAttribute('href')||'';
   if(!href||href.startsWith('#view=')||/^(?:https?:|blob:|data:)/.test(href))return;
   a.removeAttribute('href');
  };
  for(const entry of entries)for(const part of entry.addedNodes)if(part.nodeType===1){
   if(part.matches('a'))inspect(part);
   part.querySelectorAll('a[href]').forEach(inspect);
  }
 });
 offlineLinks.observe(document.querySelector('main'),{childList:true,subtree:true});
 bookmarks();tree();personPickers();
 return;
}
const tasks=[bookmarks,overview,catalogue,tree,comparison,connections,timeline,sourceSearch,studySearch,map,personPickers,personForms,openTargets];for(const task of tasks){try{task();}catch(error){console.warn('Optional genealogy enhancement unavailable:',task.name,error);}}
try{siteSearch();}catch(error){console.warn('Optional genealogy enhancement unavailable: siteSearch',error);}
for(const task of [mapFit,placeCards,placeEvents]){try{task();}catch(error){console.warn('Optional genealogy enhancement unavailable:',task.name,error);}}
try{records();}catch(error){console.warn('Optional genealogy enhancement unavailable: records',error);}
try{findingsTable();}catch(error){console.warn('Optional genealogy enhancement unavailable: findingsTable',error);}
try{catalogueViews();}catch(error){console.warn('Optional genealogy enhancement unavailable: catalogueViews',error);}
})();

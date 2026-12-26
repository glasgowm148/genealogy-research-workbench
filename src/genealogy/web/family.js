/* A connected family's page uses the same public people and geographic projection as the main map. */
window.GenealogyGeography = api=>{
  'use strict';
  const {geography,host,draw,personBy,placeBy,links,name,pe,lifespan,year,regionOfPlace}=api;
  const {node,anchor,field,fold,pager,saveQuery,root}=window.GenealogyReader;
  const family=window.GENEALOGY_MAP_FAMILIES?.find(row=>row[0]===geography.dataset.family);
  if(!family)return;
  const site=window.GENEALOGY_SITE_DATA.site;
  const routes={...site.place_routes,...site.place_urls};
  const people=family[2].map(id=>personBy.get(id)).filter(Boolean);
  const rows=people.map(person=>{
    const events=pe(person),birth=events.find(e=>e.kind.toLowerCase()==='birth');
    const places=[...new Set(events.map(e=>placeBy.get(e.place_id)).filter(Boolean))];
    const terms=fold([person.id,...(person.names||[]).map(n=>n.value),
      ...(person.external_ids||[]).map(i=>i.value),...places.flatMap(p=>[p.name,regionOfPlace(p)])].join(' '));
    const place=placeBy.get(birth?.place_id)||places[0];
    return {person,events,places,terms,place,born:year(birth?.date)??Infinity};
  }).sort((a,b)=>a.born-b.born||name(a.person).localeCompare(name(b.person))||a.person.id.localeCompare(b.person.id));
  const members=document.querySelector('[data-family-directory]');
  const address=new URLSearchParams(location.search);
  const search=node('input');search.type='search';search.placeholder='Name, ID or place';
  search.id='family-person';search.value=address.get('member')||'';
  const total=node('p',null,'reader-count'),detail=node('div',null,'place-inspector'),list=node('ul',null,'family-results');
  total.setAttribute('role','status');
  const controls=node('div',null,'reader-filters'),reset=node('button','Clear search');
  const pageSize=12;
  let shown=[],placed=new Map();
  const pages=pager('Group members',n=>render(n,true));
  controls.append(field('Search this family',search),reset);
  if(members){
    members.append(node('h2','People in this group'),controls,total,list,pages.element);
    members.hidden=false;
  }
  function placeLink(place) {
    return routes[place.id]?anchor(root+routes[place.id],place.name):node('span',place.name);
  }
  function render(index,save) {
    const count=Math.ceil(shown.length/pageSize);
    index=Math.max(0,Math.min(count-1,Number.isSafeInteger(index)?index:0));
    pages.update(index,count);
    total.textContent=shown.length+' of '+rows.length+' people in this group';
    list.replaceChildren(...shown.slice(index*pageSize,(index+1)*pageSize).map(({person,place})=>{
      const li=node('li');
      li.append(anchor(links[person.id],name(person)),node('span',lifespan(person),'meta'));
      if(place)li.append(placeLink(place));
      return li;
    }));
    if(save)saveQuery({member:search.value.trim(),memberPage:index?index+1:null});
  }
  const mapCount=node('p',null,'reader-count');
  host.after(mapCount,detail);
  detail.hidden=true;
  function filter(save,index=0){
    const words=fold(search.value).split(/\s+/).filter(Boolean);
    shown=rows.filter(row=>words.every(w=>row.terms.includes(w)));
    placed=new Map();
    for(const row of shown)for(const place of row.places){
      if(!placed.has(place.id))placed.set(place.id,new Map());
      placed.get(place.id).set(row.person.id,row.person);
    }
    const markers=new Map();
    for(const [id,visitors] of placed){
      const p=placeBy.get(id);
      if(Number.isFinite(p.latitude)&&Number.isFinite(p.longitude)&&Math.abs(p.latitude)<=90&&Math.abs(p.longitude)<=180){
        markers.set(id,[...visitors.values()]);
      }
    }
    detail.hidden=true;
    if(draw)draw(markers,[],true);
    host.hidden=!markers.size;
    mapCount.textContent=markers.size+' of '+placed.size+' recorded places mapped';
    render(index,save);
  }
  host.addEventListener('placepicked',e=>{
    const p=e.detail,visitors=placed.get(p.id);
    if(!visitors)return;
    const heading=node('h3');heading.append(placeLink(p));heading.tabIndex=-1;
    const entries=node('ul'),close=node('button','Close place');
    for(const person of [...visitors.values()].slice(0,12)){
      const li=node('li');li.append(anchor(links[person.id],name(person)));entries.append(li);
    }
    close.onclick=()=>{detail.hidden=true;host.querySelector('svg')?.focus();};
    detail.replaceChildren(heading,node('p',visitors.size+' people in the current selection'),entries,close);
    detail.hidden=false;heading.focus();
  });
  search.oninput=()=>filter(true);
  reset.onclick=()=>{search.value='';filter(true);search.focus();};
  if(!members)search.value='';
  filter(false,Number(address.get('memberPage'))-1);
};

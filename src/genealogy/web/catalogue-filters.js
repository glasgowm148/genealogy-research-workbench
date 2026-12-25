/* Geographic catalogue controls only use points and administrative names
   already in the public projection. No geocoder or address lookups. */
(() => {
  'use strict';
  const parts=p=>String(p?.name||'').split(',').map(s=>s.trim()).filter(Boolean);
  function areas(place,places) {
    const seen=new Set(), result={county:'',parish:''};
    let p=place;
    while (p&&!seen.has(p.id)) {
      seen.add(p.id);
      const [name]=parts(p);
      if (p.precision==='county'||p.precision==='district') result.county||=name;
      if (p.precision==='parish') result.parish||=name;
      p=places.get(p.parent_id);
    }
    const names=parts(place);
    if (names.length>=3) result.county||=names.at(-2);
    return result;
  }
  function km(a,b) {
    const rad=Math.PI/180;
    const h=Math.sin((a.latitude-b.latitude)*rad/2)**2+
      Math.cos(a.latitude*rad)*Math.cos(b.latitude*rad)*Math.sin((a.longitude-b.longitude)*rad/2)**2;
    return 12742*Math.asin(Math.sqrt(Math.min(1,Math.max(0,h))));
  }
  function centre(points,text,normal) {
    const query=normal(text).trim();
    if (!query) return null;
    const exact=points.filter(p=>normal(p.name)===query);
    const candidates=exact.length?exact:points.filter(p=>normal(p.name).includes(query));
    return candidates.length===1?candidates[0]:null;
  }
  const values=(arr)=>[...new Set(arr.filter(Boolean))].sort((a,b)=>a.localeCompare(b));
  function mount(api) {
    const {el,field,select,option,form,F,records,places,placeBy,locatedPlace,regionOfPlace,pe,
           norm,canonical,personBy}=api;
    const geography=new Map(places.map(p=>[p.id,areas(p,placeBy)]));
    const points=places.filter(locatedPlace);
    const names=values(points.map(p=>p.name));
    const choices=(v)=>values(v).map(t=>[t,t]);
    const menu=(key,items)=>{const n=select(items);n.name=key;return n;};
    const radius=menu('radius',[['','Text contains'],...['5','10','25','50'].map(n=>[n,'Within '+n+' km'])]);
    const counties=menu('county',[['','Any county'],...choices(places.map(p=>geography.get(p.id).county))]);
    const parishes=menu('parish',[['','Any parish'],...choices(places.map(p=>geography.get(p.id).parish))]);
    const listed=new URLSearchParams(location.search);
    for (const control of [counties,parishes]) {
      const value=listed.get(control.name);
      if (value&&![...control.options].some(o=>o.value===value)) control.append(option(value,value));
    }
    const locationInput=F('place');
    const datalist=el('datalist'),note=el('p','','hint');
    datalist.id='catalogue-nearby-places';
    note.id='catalogue-distance-note';note.setAttribute('role','status');
    locationInput.setAttribute('list',datalist.id);
    radius.setAttribute('aria-describedby',note.id);
    const nearby=field('Match location',radius),countyLabel=field('County / region',counties),parishLabel=field('Civil parish',parishes);
    nearby.hidden=!points.length&&!listed.has('radius');
    countyLabel.hidden=counties.options.length<2;
    parishLabel.hidden=parishes.options.length<2;
    locationInput.closest('label').after(nearby,countyLabel,parishLabel,note,datalist);
    const suggestions=()=>{
      const q=norm(locationInput.value).trim();
      const filtered=[];
      for (const name of names) {
        if (!q||norm(name).includes(q)) filtered.push(option(name,name));
        if (filtered.length===60) break;
      }
      datalist.replaceChildren(...filtered);
    };
    locationInput.addEventListener('focus',suggestions);
    locationInput.addEventListener('input',suggestions);
    const birth=el('input'),marriage=el('input');
    birth.name='birthSurname';marriage.name='marriageSurname';
    for (const control of [birth,marriage]) control.type='text';
    F('last_scope').closest('label').after(field('Surname at birth',birth),field('Surname after marriage',marriage));
    const normal=s=>norm(canonical(s)).trim();
    const maiden=p=>{
      const all=p?.names||[], born=all.filter(n=>n.kind==='birth');
      return (born.length?born:all).map(n=>normal(n.surname||'')).filter(Boolean);
    };
    function predicate(at) {
      const max=Number(radius.value),county=norm(counties.value),parish=norm(parishes.value);
      const anchor=max?centre(points,locationInput.value,norm):null;
      const birthName=normal(birth.value.trim()),marriedName=normal(marriage.value.trim());
      const target=form.dataset.surname;
      const inArea=Boolean(max||county||parish);
      note.hidden=!inArea;
      note.textContent=max&&!anchor?'Choose a single mapped place from the suggestions to measure the distance.':
        (max?'Distances from '+anchor.name+' use approximate points. ':'')+'Area filters use recorded places. Biography text is searched separately.';
      const selected=new Set();
      if (inArea) for (const p of places) {
        const area=geography.get(p.id);
        if (county&&norm(area.county)!==county||parish&&norm(area.parish)!==parish) continue;
        if (max&&(!anchor||!locatedPlace(p)||km(p,anchor)>max)) continue;
        selected.add(p.id);
      }
      return row=>{
        if (birthName&&!maiden(row.p).includes(birthName)) return false;
        if (marriedName) {
          if (target&&!row.bornSurname) return false;
          const found=row.p.names?.some(n=>n.kind==='married'&&normal(n.surname||'')===marriedName)||
            row.spouses.some(id=>maiden(personBy.get(id)).includes(marriedName));
          if (!found) return false;
        }
        if (!inArea) return true;
        return pe(row.p).some(e=>selected.has(e.place_id)&&
          (!['birth','death','marriage'].includes(at)||(at==='marriage'?/^marriage/.test(e.kind):e.kind===at)));
      };
    }
    const perPage=menu('perPage',[25,50,100,250].map(n=>[String(n),String(n)]));
    perPage.value='50';
    const counts=[['count:desc','Most people first'],['count:asc','Fewest people first']];
    const locationSort=menu('locationSort',[['geography','Geographic order'],['name:asc','Location A–Z'],['name:desc','Location Z–A'],...counts]);
    const familySort=menu('familySort',[['name:asc','Ancestor name A–Z'],...counts,['birth:asc','Oldest ancestor first'],['birth:desc','Youngest ancestor first']]);
    const split=menu('mapSplit',[['parish','Parish / locality'],['county','County / region']]);
    const region=menu('mapRegion',[['','All regions'],...choices(points.map(p=>regionOfPlace(p)))]);
    const mapControls=el('div',undefined,'catalogue-map-filters');
    mapControls.append(field('Group markers by',split),field('Map region',region));
    const locationField=field('Order locations',locationSort),familyField=field('Order families',familySort);
    const pageField=field('People per page',perPage);
    const readerState=[perPage,locationSort,familySort,split,region].map(n=>[n.name,n]);
    const lookup=new Map(records.map(r=>[r.p.id,r]));
    function ordering(rows,location,branch,placeAt) {
      const places=new Map(),families=new Map();
      const loc=locationSort.value,fam=familySort.value;
      for (const r of rows) {
        if (location&&loc.startsWith('count')) places.set(placeAt(r),(places.get(placeAt(r))||0)+1);
        if (branch&&fam.startsWith('count')) families.set(r.branch,(families.get(r.branch)||0)+1);
      }
      return (x,y,family)=>{
        if (!x||!y||x===y) return 0;
        const mode=family?fam:loc, counts=family?families:places;
        const dir=mode.endsWith('desc')?-1:1;
        if (mode.startsWith('count')) return dir*(counts.get(x)-counts.get(y));
        if (mode.startsWith('birth')) {
          const a=lookup.get(x)?.birth,b=lookup.get(y)?.birth;
          return a&&b?dir*(a-b):Number(!a)-Number(!b);
        }
        if (!family&&mode==='geography') {
          const geo=s=>s.split(', ').reverse().join(', ');
          return geo(x).localeCompare(geo(y));
        }
        return !family?dir*x.localeCompare(y):0;
      };
    }
    function marker(pl) {
      if (!locatedPlace(pl)||region.value&&regionOfPlace(pl)!==region.value) return null;
      if (split.value!=='county') return pl;
      const county=geography.get(pl.id).county,area=regionOfPlace(pl);
      if (!county) return pl;
      return {...pl,name:county===area?county:county+', '+area,id:JSON.stringify([county,area]),aggregate:true};
    }
    function restore(params) {
      const v=params.get('mapRegion');
      if (v==='ie'||v==='sct') {
        const label=v==='ie'?'Ireland':'Scotland';
        if ([...region.options].some(o=>o.value===label)) params.set('mapRegion',label);
      }
    }
    const chips=el('div',undefined,'catalogue-chips');
    chips.setAttribute('aria-label','Applied filters');chips.setAttribute('role','group');
    const titles={sex:'Gender',q:'Search',surname:'Surname',exact:'Exact spelling',
      spouse:'Spouse',father:'Father',mother:'Mother',sibling:'Sibling',child:'Child'};
    function updateChips(state,keep,value,defaults,clear) {
      const buttons=[];
      for (const [key,n] of state) {
        if (keep.has(key)||!value(n).trim()||value(n)===defaults.get(n)) continue;
        const label=n.labels?.[0];
        const name=titles[key]||label?.querySelector('span')?.textContent||label?.firstChild?.textContent?.trim()||
          label?.textContent?.trim()||key.replaceAll('_',' ');
        const text=n.type==='checkbox'?name:name+' · '+(n.selectedOptions?.[0]?.textContent||value(n));
        const button=el('button',text+' ×');button.type='button';
        const index=buttons.length;
        button.setAttribute('aria-label','Remove filter '+text);
        button.onclick=()=>{
          clear(n);
          (chips.children[index]||chips.lastElementChild||F('q')).focus();
        };
        buttons.push(button);
      }
      chips.replaceChildren(...buttons);chips.hidden=!buttons.length;
    }
    return {readerState,locationField,familyField,pageField,perPage,ordering,predicate,marker,mapControls,restore,
            chips,updateChips};
  }
  if (typeof module!=='undefined'&&module.exports) module.exports={areas,km,centre};
  else window.GenealogyCatalogueFilters={mount};
})();

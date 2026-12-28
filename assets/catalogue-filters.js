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
    const mapEvents=menu('mapEvents',[['all','All events and records'],['birth','Births'],['death','Deaths'],
      ['marriage','Marriages'],['record','Cited records']]);
    const region=menu('mapRegion',[['','All regions'],...choices(points.map(p=>regionOfPlace(p)))]);
    const mapControls=el('div',undefined,'catalogue-map-filters');
    const mapOnly=el('input');mapOnly.type='checkbox';mapOnly.name='mapOnly';
    const only=el('label',undefined,'check');only.append(mapOnly,'Map only');
    const regionChoices=el('div',undefined,'catalogue-map-regions');
    const splitChoices=el('div',undefined,'catalogue-map-regions');
    for (const [menu,container,key,label] of [[region,regionChoices,'region','Map region'],[split,splitChoices,'split','Split map by']]) {
      container.setAttribute('role','group');container.setAttribute('aria-label',label);
      for(const option of [...menu.options].slice(0,10)) {
        const b=el('button',option.textContent);b.type='button';b.dataset[key]=option.value;
        b.onclick=()=>{menu.value=option.value;menu.dispatchEvent(new Event('change',{bubbles:true}));};
        container.append(b);
      }
    }
    const regionField=field('Map region',region);
    regionField.hidden=region.options.length<=10;
    regionChoices.hidden=region.options.length<3;
    // Both entry points edit the same date fields, including when the map is closed.
    const years=el('div',undefined,'catalogue-years'),track=el('div',undefined,'catalogue-year-track');
    years.setAttribute('role','group');years.setAttribute('aria-label','Year range');
    const scope=select([['birth','Birth years'],['death','Death years'],['','Any date']]);
    scope.setAttribute('aria-label','Year range applies to');
    const resetYears=el('button','Reset');resetYears.type='button';
    resetYears.setAttribute('aria-label','Reset year range');
    const dates=[F('year_from'),F('year_to')],type=F('date_type'),mirrors=[];
    const applyYears=()=>{
      type.value=scope.value;
      dates.forEach((input,i)=>{input.value=mirrors[i].edit.value;});
      type.dispatchEvent(new Event('change',{bubbles:true}));
    };
    const rail=el('div',undefined,'catalogue-year-rail');
    rail.setAttribute('aria-hidden','true');track.append(rail);
    for (const [i,label] of ['From','To'].entries()) {
      const grip=el('div',undefined,'catalogue-year-grip');
      const edit=el('input'),slider=el('input');
      edit.type='number';edit.inputMode='numeric';edit.placeholder='Any';
      edit.min=dates[i].min;edit.max=dates[i].max;
      slider.type='range';
      edit.setAttribute('aria-label',i?'End year':'Start year');
      slider.setAttribute('aria-label',i?'Latest year':'Earliest year');
      slider.oninput=()=>{
        const v=mirrors[1-i].edit.valueAsNumber;
        edit.value=Number.isFinite(v)?String((i?Math.max:Math.min)(v,slider.valueAsNumber)):slider.value;
        applyYears();
      };
      edit.oninput=()=>{if (edit.validity.valid) applyYears();};
      edit.onchange=()=>{if (!edit.validity.valid) syncYears();};
      edit.onkeydown=e=>{if(e.key==='Enter') edit.blur();};
      // Keep the native range for assistive technology and keyboard input.
      // The two visible handles share a scale, so neither can cross the other.
      let drag;
      grip.onpointerdown=e=>{
        if (e.target===edit||e.button!==0||drag) return;
        const width=rail.getBoundingClientRect().width;
        if (!width) return;
        e.preventDefault();
        grip.setPointerCapture(e.pointerId);slider.focus({preventScroll:true});
        drag={id:e.pointerId,left:e.clientX,start:slider.valueAsNumber,scale:(slider.max-slider.min)/width};
        grip.classList.add('dragging');
      };
      grip.onpointermove=e=>{
        if (!drag||e.pointerId!==drag.id) return;
        const v=Math.round(drag.start+(e.clientX-drag.left)*drag.scale);
        if (v!==slider.valueAsNumber) {slider.value=v;slider.oninput();}
      };
      grip.onlostpointercapture=()=>{drag=null;grip.classList.remove('dragging');};
      mirrors.push({slider,edit});
      grip.append(slider,el('span',label),edit);track.append(grip);
    }
    scope.onchange=applyYears;
    resetYears.onclick=()=>{
      scope.value='';mirrors.forEach(m=>{m.edit.value='';});applyYears();scope.focus();
    };
    function syncYears(){
      let [a,b]=dates.map(n=>n.valueAsNumber);
      if (a>b) [a,b]=[b,a];
      const empty=!Number.isFinite(a)&&!Number.isFinite(b);
      scope.value=type.value||(empty&&document.activeElement!==scope?'birth':'');
      resetYears.disabled=empty&&!type.value;
      for (const [i,{slider,edit}] of mirrors.entries()) {
        const v=i?b:a;
        slider.min=Math.min(1200,a||1200,b||1200);
        slider.max=Math.max(2050,a||2050,b||2050);
        const bounded=Number.isFinite(v);
        slider.value=bounded?String(v):i?slider.max:slider.min;
        const fraction=(slider.valueAsNumber-slider.min)/(slider.max-slider.min);
        track.style.setProperty(i?'--end':'--start',100*fraction+'%');
        slider.setAttribute('aria-valuetext',bounded?String(v):i?'No end year':'No start year');
        if (document.activeElement!==edit) edit.value=bounded?String(v):'';
      }
    }
    years.append(scope,track,resetYears);
    const mapNote=el('p',undefined,'meta');
    function syncMap() {
      for (const button of regionChoices.children) button.setAttribute('aria-pressed',String(button.dataset.region===region.value));
      for (const b of splitChoices.children) b.setAttribute('aria-pressed',String(b.dataset.split===split.value));
      const type=F('date_type').value;
      mapNote.textContent=(type==='birth'?'Birth years':type==='death'?'Death years':'Years of any recorded event')+
        ' filter people. The map includes their selected locations across all years. Indentation shows a recorded parent link.';
    }
    mapControls.append(regionChoices,regionField,splitChoices,field('Map locations',mapEvents),only,mapNote);
    const mapSettings=()=>JSON.stringify([split.value,region.value,mapEvents.value,type.value]);
    const locationField=field('Order locations',locationSort),familyField=field('Order families',familySort);
    const pageField=field('People per page',perPage);
    const readerState=[perPage,locationSort,familySort,split,region,mapOnly,mapEvents].map(n=>[n.name,n]);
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
      if (split.value!=='county') {
        const parish=geography.get(pl.id).parish;
        if (!parish) return pl;
        const county=geography.get(pl.id).county, area=regionOfPlace(pl);
        return {...pl,id:JSON.stringify(['parish',parish,county,area]),name:parish};
      }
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
    const fatherWork=el('nav',undefined,'catalogue-father-work');
    fatherWork.setAttribute('aria-label','Father amendment totals');
    const fathers=records.flatMap(r=>r.changes.filter(c=>c.relation==='father'));
    const links=fathers.filter(c=>['add','replace'].includes(c.action));
    const grades=new Map();
    for(const c of links)grades.set(c.after,(grades.get(c.after)||0)+1);
    function amendmentLink(action,label,confidence){
      const a=el('a',label);
      const args=new URLSearchParams({needs_update:'1',change_relationship:'father',change_action:action,sort:'priority'});
      if(confidence)args.set('change_confidence',confidence);
      a.href='catalogue.html?'+args+'#catalogue-filters';
      return a;
    }
    fatherWork.append(el('strong','All pending father work'),
      amendmentLink('topology',links.length.toLocaleString()+' new or replaced links'));
    const added=links.filter(c=>c.action==='add').length;
    if(added)fatherWork.append(amendmentLink('add',added.toLocaleString()+' added'));
    if(added<links.length)fatherWork.append(amendmentLink('replace',(links.length-added).toLocaleString()+' replaced'));
    for(const [grade,n] of grades){
      const key=grade==='unknown'?'unrated':grade;
      const label=[...F('change_confidence').options].find(o=>o.value===key)?.textContent;
      if(label)fatherWork.append(amendmentLink('topology',n.toLocaleString()+' '+label,key));
    }
    const regraded=fathers.length-links.length;
    fatherWork.append(amendmentLink('regrade',regraded.toLocaleString()+' confidence change'+(regraded===1?'':'s')));
    const chips=el('div',undefined,'catalogue-chips');
    chips.setAttribute('aria-label','Applied filters');chips.setAttribute('role','group');
    const titles={sex:'Gender',q:'Search',first:'First name',last:'Last name',name:'Full name',surname:'Surname',
      place:'Any location',exclude_place:'Exclude location',exact:'Exact name spelling',year_from:'From year',
      year_to:'To year',birthSurname:'Surname at birth',marriageSurname:'Surname after marriage',
      spouse:'Spouse',father:'Father',mother:'Mother',sibling:'Sibling',child:'Child'};
    function updateChips(state,keep,value,defaults,clear,reopen) {
      const buttons=[],selected=new Map(state);
      const get=k=>selected.has(k)?value(selected.get(k)).trim():'';
      const collected=new Set();
      const singleLocation=get('place')&&get('place_type');
      for (const [key,n] of state) {
        if (key==='q'||(key==='place_type'&&singleLocation)) continue;
        if (keep.has(key)||collected.has(key)||!get(key)||value(n)===defaults.get(n)) continue;
        const label=n.labels?.[0];
        let name=titles[key]||label?.querySelector('span')?.textContent||label?.firstChild?.textContent?.trim()||
          label?.textContent?.trim()||key.replaceAll('_',' ');
        let description=n.selectedOptions?.[0]?.textContent||get(key);
        const controls=[n];
        function combine(...keys) {
          for (const k of keys) if (k!==key&&get(k)) {
            collected.add(k);controls.push(selected.get(k));
          }
        }
        if (key==='sex') description=({M:'Male',F:'Female'})[description]||description;
        if (key==='last'&&get('last_scope')) {
          name=selected.get('last_scope').selectedOptions[0].textContent;combine('last_scope');
        }
        if (['date_type','year_from','year_to'].includes(key)&&(get('year_from')||get('year_to'))) {
          let a=get('year_from'),b=get('year_to');
          if (a&&b&&Number(a)>Number(b)) [a,b]=[b,a];
          name=({birth:'Birth',death:'Death'})[get('date_type')]||'Any date';
          description=a&&b?(a===b?a:a+'–'+b):a?a+' or later':b+' or earlier';
          combine('date_type','year_from','year_to');
        }
        if (singleLocation&&key==='place') {
          name=selected.get('place_type').selectedOptions[0].textContent+' location';
          if (!get('exclude_place')) combine('place_type');
        }
        if (key==='place'&&get('radius')) controls.push(selected.get('radius'));
        const text=n.type==='checkbox'?name:name+' · '+description;
        const chip=el('span',undefined,'catalogue-chip');
        const edit=el('button',text,'catalogue-chip-text'),remove=el('button','×','catalogue-chip-remove');
        edit.type=remove.type='button';
        edit.title='Edit this filter';
        edit.onclick=event=>{event.stopPropagation();reopen(n);};
        remove.setAttribute('aria-label','Remove filter '+text);
        const index=buttons.length;
        remove.onclick=()=>{
          clear(...controls);
          const next=chips.children[index]||chips.lastElementChild;
          (next?.querySelector('.catalogue-chip-remove')||F('q')).focus();
        };
        chip.append(edit,remove);buttons.push(chip);
      }
      chips.replaceChildren(...buttons);chips.hidden=!buttons.length;
    }
    return {readerState,locationField,familyField,pageField,perPage,ordering,predicate,marker,mapControls,mapOnly,syncMap,years,syncYears,restore,
            chips,updateChips,fatherWork,mapEvents,mapSettings,counties:()=>split.value==='county',births:()=>mapEvents.value==='birth'};
  }
  if (typeof module!=='undefined'&&module.exports) module.exports={areas,km,centre};
  else window.GenealogyCatalogueFilters={mount};
})();

/* A catalogue point represents public event or record locations. Distinct
   people are counted separately for each place, pin and filtered region. */
(() => {
  'use strict';
  const count=n=>n.toLocaleString()+(n===1?' person':' people');
  const ordered=(a,b)=>b.people.size-a.people.size||a.name.localeCompare(b.name);
  function model(records,addresses,marker) {
    const groups=new Map(),pins=new Map(),mapped=new Set();
    for (const {p} of records) for (const {place,kind} of addresses(p)) {
      const area=marker(place);
      if (!area) continue;
      if (!groups.has(area.id)) groups.set(area.id,{
        name:area.name,people:new Map(),places:new Map(),kinds:new Map(),latitude:0,longitude:0
      });
      const group=groups.get(area.id);
      if (!group.places.has(place.id)) {
        group.places.set(place.id,place);
        for (const key of ['latitude','longitude']) group[key]+=(place[key]-group[key])/group.places.size;
      }
      group.people.set(p.id,p);
      if (!group.kinds.has(p.id)) group.kinds.set(p.id,new Set());
      group.kinds.get(p.id).add(kind);
      mapped.add(p.id);
    }
    const rows=[...groups.values()].sort(ordered);
    for (const row of rows) {
      const key=row.latitude+','+row.longitude;
      if (!pins.has(key)) pins.set(key,{latitude:row.latitude,longitude:row.longitude,
        name:row.name,people:new Map(),places:new Map(),kinds:new Map(),rows:[]});
      const pin=pins.get(key);
      row.pin=pin;
      pin.rows.push(row);
      for (const [id,p] of row.people) {
        pin.people.set(id,p);
        if (!pin.kinds.has(id)) pin.kinds.set(id,new Set());
        for (const k of row.kinds.get(id)) pin.kinds.get(id).add(k);
      }
      for (const [id,place] of row.places) pin.places.set(id,place);
    }
    for(const pin of pins.values()) pin.name=pin.rows.map(r=>r.name).join(' · ');
    return {rows,pins:[...pins.values()].sort(ordered),mapped:mapped.size,total:records.length};
  }

  // Only nest people under a visible parent. The display preference never
  // changes an assessment, and cycles and repeated parent links are harmless.
  function families(people,parents,compare) {
    const nodes=new Map([...people.values()].sort(compare).map(p=>[p.id,{p,children:[]}]));
    const roots=new Map();
    function root(node) {
      while (roots.has(node)) {
        const next=roots.get(node);
        if (roots.has(next)) roots.set(node,roots.get(next));
        node=next;
      }
      return node;
    }
    for (const node of nodes.values()) {
      const choices=parents(node.p).filter(x=>nodes.has(x.id)&&x.rank>0).sort((a,b)=>b.rank-a.rank);
      for (const link of choices) {
        const parent=nodes.get(link.id);
        const ancestor=root(parent);
        if (ancestor===node) continue;
        roots.set(node,ancestor);
        node.parent=parent;
        node.label=link.label;
        parent.children.push(node);
        break;
      }
    }
    const stack=[...nodes.values()].filter(n=>!n.parent).reverse().map(n=>[n,0]),out=[];
    while (stack.length) {
      const [node,depth]=stack.pop();
      out.push({p:node.p,depth,label:node.label,parent:node.parent?.p});
      for (let i=node.children.length-1;i>=0;i--) stack.push([node.children[i],depth+1]);
    }
    return out;
  }

  function mount(target,api) {
    const {el,svgEl,name,norm,personLink,placeUrls,world,filters,parents,lifespan}=api;
    const layout=el('div',undefined,'catalogue-map-layout');
    const stage=el('div',undefined,'catalogue-map-stage');
    const svg=svgEl('svg',{role:'group',tabindex:0,'aria-label':'Mapped places. Arrow keys pan, plus and minus zoom, Home fits all places.'});
    const land=svgEl('image',{href:world,x:0,y:0,width:900,height:450,'pointer-events':'none'});
    const overlay=svgEl('g'),controls=el('div',undefined,'catalogue-map-controls');
    controls.setAttribute('role','group');controls.setAttribute('aria-label','Map controls');
    svg.append(land,overlay);
    function button(text,action,label){
      const b=el('button',text);b.type='button';b.onclick=action;
      if(label){b.title=label;b.setAttribute('aria-label',label);}
      return b;
    }
    const sidebar=el('aside',undefined,'catalogue-map-sidebar');
    sidebar.setAttribute('aria-label','Mapped locations');
    const search=el('input');search.type='search';search.autocomplete='off';
    const heading=el('h3'),items=el('ol',undefined,'catalogue-map-list');
    const summary=el('p',undefined,'hint'),focus=el('section',undefined,'catalogue-pin');
    const morePlaces=button('More places',()=>extend(true));
    const key=el('div',undefined,'catalogue-map-key');
    key.append(el('span','Recorded place'),el('span','Broad or uncertain'));
    const more=button('Show more people',()=>addPeople(true));
    const close=button('Close place',()=>dismiss(true));
    const overview=button('‹ All results',()=>{dismiss(false);fit();search.focus();});
    const zoomIn=button('+',()=>zoom(1.75),'Zoom in'),zoomOut=button('−',()=>zoom(1/1.75),'Zoom out');
    controls.append(zoomIn,zoomOut,button('Fit',()=>fit(selected),'Fit current view'),overview);
    stage.append(svg,controls,key);
    sidebar.append(search,focus,heading,items,morePlaces);
    layout.append(stage,sidebar);target.replaceChildren(summary,layout);
    const MINSIZE=.025, MAXSIZE=900;
    let cx=450,cy=225,width=900,aspect=2,zoomScale=1,rows=[],pins=[],selected,visible=[],previous,origin;
    let family=[],peopleList,drag,swallow=false;
    function xy(row){return [(180+row.longitude)*2.5,(90-row.latitude)*2.5];}
    function draw() {
      const box=svg.getBoundingClientRect(),w=box.width||900,h=box.height||450;
      aspect=w/h;
      width=Math.max(MINSIZE,Math.min(MAXSIZE,width));
      const height=width/aspect;
      cx=Math.min(900,Math.max(0,cx));cy=Math.min(450,Math.max(0,cy));
      svg.setAttribute('viewBox',[cx-width/2,cy-height/2,width,height].join(' '));
      zoomScale=width/w;
      zoomIn.disabled=width<=MINSIZE;zoomOut.disabled=width>=MAXSIZE;
      for (const pin of pins) {
        const [x,y]=xy(pin),on=Math.abs(x-cx)<=width/2&&Math.abs(y-cy)<=height/2;
        pin.g.setAttribute('transform',`translate(${x} ${y}) scale(${zoomScale})`);
        pin.g.setAttribute('tabindex',on?'0':'-1');
        pin.g.classList.toggle('is-active',pin===selected||pin===selected?.pin);
      }
    }
    function fit(row) {
      const box=svg.getBoundingClientRect();
      aspect=(box.width||900)/(box.height||450);
      if (row) {
        [cx,cy]=xy(row);width=Math.min(width,4);
      } else if (pins.length) {
        let x1=900,x2=0,y1=450,y2=0;
        for(const pin of pins) {
          const [x,y]=xy(pin);
          x1=Math.min(x,x1);x2=Math.max(x,x2);y1=Math.min(y,y1);y2=Math.max(y,y2);
        }
        cx=(x1+x2)/2;cy=(y1+y2)/2;
        width=Math.max(6,1.24*(x2-x1),1.38*(y2-y1)*aspect);
      } else {cx=450;cy=225;width=900;}
      draw();
    }
    function zoom(factor,x=0,y=0){
      const next=Math.max(MINSIZE,Math.min(MAXSIZE,width/factor));
      cx+=(width-next)*x;cy+=(width-next)*y/aspect;width=next;draw();
    }
    svg.addEventListener('wheel',e=>{
      if(!e.ctrlKey&&document.activeElement!==svg&&!svg.contains(document.activeElement)) return;
      e.preventDefault();
      const r=svg.getBoundingClientRect();
      zoom(e.deltaY<0?1.3:1/1.3,(e.clientX-r.left)/r.width-.5,(e.clientY-r.top)/r.height-.5);
    },{passive:false});
    svg.onkeydown=e=>{
      if(e.altKey||e.ctrlKey||e.metaKey) return;
      if(e.key==='Home') fit();
      else if(e.key==='+'||e.key==='=') zoom(1.75);
      else if(e.key==='-') zoom(1/1.75);
      else if(e.key==='Escape'&&selected){dismiss(true);fit();}
      else {
        const move={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key];
        if(!move)return;
        cx+=move[0]*width*.15;cy+=move[1]*(width/aspect)*.15;draw();
      }
      e.preventDefault();
    };
    svg.onpointerdown=e=>{
      if(e.button!==0||!e.isPrimary) return;
      swallow=false;drag={x:e.clientX,y:e.clientY,cx,cy,id:e.pointerId};
      if(!e.target.closest('.catalogue-map-marker'))svg.focus({preventScroll:true});
    };
    svg.onpointermove=e=>{
      if (!drag||e.pointerId!==drag.id||!e.buttons) return;
      const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
      if(!swallow&&Math.hypot(dx,dy)<4) return;
      if(!swallow)svg.setPointerCapture(e.pointerId);
      swallow=true;cx=drag.cx-dx*zoomScale;cy=drag.cy-dy*zoomScale;draw();
    };
    svg.onpointerup=svg.onpointercancel=svg.onlostpointercapture=()=>{drag=null;};
    if(typeof ResizeObserver!=='undefined') {
      const observer=new ResizeObserver(()=>{if(svg.getBoundingClientRect().width)draw();});
      observer.observe(svg);
    }

    function addPeople(focusNext) {
      const start=peopleList.children.length;
      for(const {p,depth,label,parent} of family.slice(start,start+25)) {
        const li=el('li'),life=lifespan(p);
        li.style.marginLeft=Math.min(depth,5)*10+'px';
        li.append(personLink(p));
        if(life)li.append(' ('+life+')');
        if(parent)li.append(el('small','Child of '+name(parent)+' · '+label));
        li.append(el('small',[...selected.kinds.get(p.id)].join(', ')));
        peopleList.append(li);
      }
      more.hidden=family.length<=peopleList.children.length;
      if(focusNext)peopleList.children[start]?.querySelector('a')?.focus();
    }
    function inspect(row,from) {
      origin=from;selected=row;overview.hidden=false;
      const title=el('h3',row.name),details=el('details'),places=el('ul');
      details.append(el('summary','Recorded places and precision'),places);
      for(const pl of row.places.values()) {
        const li=el('li'),href=placeUrls[pl.id];
        if(href){const a=el('a',pl.name);a.href=href;li.append(a);}
        else li.append(pl.name);
        li.append(' · '+(pl.precision||'precision not stated'));places.append(li);
      }
      family=families(row.people,parents,(a,b)=>name(a).localeCompare(name(b)));
      peopleList=el('ul',undefined,'catalogue-pin-people');addPeople(false);
      focus.replaceChildren(title,el('p',count(family.length)),details,peopleList,more,close);
      focus.hidden=false;
      heading.hidden=items.hidden=morePlaces.hidden=search.hidden=true;
      title.tabIndex=-1;fit(row);title.focus();sidebar.scrollTop=0;
    }
    function dismiss(restore) {
      const active=origin;
      selected=null;origin=null;family=[];peopleList=null;
      focus.replaceChildren();focus.hidden=overview.hidden=true;
      heading.hidden=items.hidden=search.hidden=false;
      morePlaces.hidden=items.children.length>=visible.length;
      if(restore){draw();(active?.isConnected?active:search).focus();}
    }
    function extend(focusNext){
      const start=items.children.length;
      for(const row of visible.slice(start,start+60)){
        const li=el('li');
        const choose=button(row.name,()=>inspect(row,choose));
        choose.onmouseenter=()=>row.pin.g.classList.add('is-active');
        choose.onmouseleave=()=>row.pin.g.classList.remove('is-active');
        li.append(choose,' · '+count(row.people.size));
        const people=[];
        for (const p of row.people.values()){people.push(p);if(people.length===5)break;}
        const preview=el('small');
        people.forEach((p,i)=>{if(i)preview.append(', ');preview.append(personLink(p));});
        if(row.people.size>people.length)preview.append(' and '+(row.people.size-people.length).toLocaleString()+' more');
        li.append(preview);items.append(li);
      }
      morePlaces.hidden=items.children.length>=visible.length;
      if(focusNext)items.children[start]?.querySelector('button')?.focus();
    }
    function browse(){
      const words=norm(search.value).trim().split(/\s+/).filter(Boolean);
      visible=words.length?rows.filter(r=>words.every(w=>r.search.includes(w))):rows;
      heading.textContent=visible.length?visible.length.toLocaleString()+(visible.length===1?' place':' places'):'No matching places';
      items.replaceChildren();extend(false);
    }
    sidebar.onkeydown=e=>{
      if(e.key==='Escape'&&selected){e.preventDefault();dismiss(true);}
    };
    search.oninput=browse;
    search.onkeydown=e=>{if(e.key==='Enter'&&visible.length===1){e.preventDefault();inspect(visible[0],search);}};
    function show(matches) {
      filters.syncMap();
      const state=filters.mapSettings();
      if(previous&&previous.state===state&&previous.ids.size===matches.length&&matches.every(({p})=>previous.ids.has(p.id))){
        draw();return;
      }
      previous={state,ids:new Set(matches.map(r=>r.p.id))};
      const map=model(matches,api.addresses,filters.marker);
      rows=map.rows;pins=map.pins;dismiss(false);
      for(const row of rows) row.search=norm([row.name,...Array.from(row.places.values(),p=>p.name)].join(' '));
      const hint=filters.counties()?'Find a county, region or place':'Find a parish or place';
      search.placeholder=hint;search.setAttribute('aria-label',hint);
      const descriptor=filters.births()?'a birth place':'a location';
      summary.textContent=`${map.mapped.toLocaleString()} of ${map.total.toLocaleString()} matching ${map.total===1?'person has':'people have'} ${descriptor} with supplied coordinates in this view · ${(map.total-map.mapped).toLocaleString()} unmapped`;
      overlay.replaceChildren();
      const max=pins[0]?.people.size||1;
      for(const pin of pins) {
        const n=pin.people.size,label=pin.name+': '+count(n);
        const g=svgEl('g',{class:'catalogue-map-marker',role:'button','aria-label':label});
        const title=svgEl('title');title.textContent=label;
        const broad=[...pin.places.values()].some(p=>!p.precision||['county','approximate','region','district','country'].includes(p.precision));
        const dot=svgEl('circle',{r:Math.min(20,8+Math.log2(n)*1.8),'stroke-width':1.5});
        const weight=max<=1?0:Math.log(n)/Math.log(max);
        const shade=Math.round(86-weight*60);
        const dark=!broad&&shade<53;
        dot.style.fill=broad?'#f6dfaf':`hsl(155 38% ${dark?Math.min(35,shade):Math.max(58,shade)}%)`;
        if(broad)g.classList.add('broad');
        g.append(title,dot);
        if(n>1){
          const text=svgEl('text',{x:0,y:0,'font-size':10});text.textContent=String(n);
          text.style.fill=dark?'white':'#102f28';g.append(text);
        }
        pin.g=g;overlay.append(g);
        g.onclick=()=>{if(!swallow)inspect(pin,g);};
        g.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();inspect(pin,g);}};
      }
      fit();browse();
    }
    return {show};
  }
  if (typeof module!=='undefined'&&module.exports) module.exports={model,families};
  else window.GenealogyCatalogueMap={mount};
})();

/* Controls shared by the two research maps. The inset and all point labels work offline. */
window.GenealogyMapNavigation = api => {
  'use strict';
  const {host,panel,svg,controls,svgEl,world,info} = api;
  const {node} = window.GenealogyReader;
  const container=host.closest('.geo-workspace,.record-map-layout')||host;
  const frame=node('div',null,'map-inset'), windowBox=node('span');
  frame.setAttribute('aria-hidden','true');frame.hidden=true;
  const land=node('img');land.alt='';land.src=world;
  frame.append(land,windowBox);panel.append(frame);
  const inset=node('button','Overview');inset.type='button';inset.setAttribute('aria-pressed','false');
  controls.append(inset);
  let current;
  function setInset(box) {
    current=box;
    if (frame.hidden) return;
    const left=Math.max(0,box.x),top=Math.max(0,box.y);
    const right=Math.min(900,box.x+box.w),bottom=Math.min(450,box.y+box.h);
    windowBox.hidden=right<=left||bottom<=top;
    Object.assign(windowBox.style,{left:left/9+'%',top:top/4.5+'%',
      width:Math.max(0,right-left)/9+'%',height:Math.max(0,bottom-top)/4.5+'%'});
  }
  inset.onclick=()=>{
    frame.hidden=!frame.hidden;inset.setAttribute('aria-pressed',String(!frame.hidden));
    if (current) setInset(current);
  };
  if (container.requestFullscreen && document.fullscreenEnabled!==false) {
    const enlarge=node('button','Full screen');enlarge.type='button';controls.append(enlarge);
    enlarge.onclick=async()=>{
      try {
        if (document.fullscreenElement===container) await document.exitFullscreen();
        else await container.requestFullscreen();
      } catch {info.textContent='Full screen is unavailable in this browser.';}
    };
    container.addEventListener('fullscreenchange',()=>{
      enlarge.textContent=document.fullscreenElement===container?'Exit full screen':'Full screen';
    });
  }
  const expanded=svgEl('g',{class:'map-spread'});
  svg.append(expanded);
  let origin;
  function close(returnFocus=false) {
    if (!expanded.childElementCount) return;
    expanded.replaceChildren();
    if (returnFocus&&origin?.isConnected) origin.focus({preventScroll:true});
    origin=null;
  }
  host.addEventListener('mapviewport',e=>{setInset(e.detail);close();});
  host.addEventListener('placepicked',()=>close());
  svg.addEventListener('keydown',e=>{
    if (e.key==='Escape'&&expanded.childElementCount) {
      e.preventDefault();e.stopPropagation();close(true);
    }
  });
  return function spread(entries,point,x,y,scale) {
    close();
    if (entries.length>18) return; // The numbered list still works for a large cluster.
    origin=point;
    const radius=Math.max(40,entries.length*4.6)*scale;
    let index=0;
    for (const marker of entries) {
      const angle=index++*2*Math.PI/entries.length-Math.PI/2;
      const cx=x+radius*Math.cos(angle),cy=y+radius*Math.sin(angle);
      const line=svgEl('line',{x1:x,y1:y,x2:cx,y2:cy,'vector-effect':'non-scaling-stroke'});
      const button=svgEl('g',{role:'button',tabindex:0,'aria-label':'Inspect '+marker.p.name});
      const circle=svgEl('circle',{cx,cy,r:12*scale});
      const text=svgEl('text',{x:cx,y:cy,'text-anchor':'middle','dominant-baseline':'central','font-size':12*scale});
      text.textContent=index;
      const title=svgEl('title');title.textContent=marker.p.name;
      const inspect=()=>{
        host.dispatchEvent(new CustomEvent('placepicked',{detail:marker.p}));
        const detail=container.querySelector('.place-inspector');
        if (detail) {detail.tabIndex=-1;detail.focus();}
      };
      button.addEventListener('click',inspect);
      button.addEventListener('keydown',e=>{
        if (e.key==='Enter'||e.key===' ') {e.preventDefault();inspect();}
      });
      button.append(title,circle,text);expanded.append(line,button);
    }
  };
};


window.GenealogyLocationList = api => {
  'use strict';
  const {host,detail,personBy,personLink,vitalPlaces,relatives}=api;
  const {node,anchor}=window.GenealogyReader;
  const menu=node('details',null,'geo-location-list');
  const heading=node('summary','Locations'),list=node('ol'),more=node('button','Show more locations');
  list.id='location-list';more.type='button';menu.append(heading,list,more);
  let locations=[],shown=0;
  function advance() {
    for (const {p,n} of locations.slice(shown,shown+30)) {
      const li=node('li'),button=node('button',p.name+' · '+n.toLocaleString());
      button.type='button';
      button.onclick=()=>{
        host.dispatchEvent(new CustomEvent('maplocate',{detail:p}));
        host.dispatchEvent(new CustomEvent('placepicked',{detail:p}));
        detail.tabIndex=-1;detail.focus();
      };
      li.append(button);list.append(li);
    }
    shown=list.children.length;more.hidden=shown>=locations.length;
  }
  more.onclick=()=>{const index=shown;advance();list.children[index]?.querySelector('button')?.focus();};
  function update(points) {
    locations=[...points.values()].filter(rows=>rows.length).map(rows=>({p:rows[0].place,n:rows.length}));
    locations.sort((a,b)=>b.n-a.n||a.p.name.localeCompare(b.p.name));
    heading.textContent='Mapped locations · '+locations.length.toLocaleString();
    shown=0;list.replaceChildren();advance();
  }
  function audit(rows) {
    const records=new Map();
    for (const row of rows) {
      if (row.overlay) continue;
      for (const pid of row.matched) {
        if (!records.has(pid)) records.set(pid,new Set());
        if (row.url) records.get(pid).add(row.url);
      }
    }
    if (!records.size) return null;
    const checks=node('details',null,'geo-profile-audit'),items=node('ul'),next=node('button','More profiles');
    checks.append(node('summary','Profile audit · '+records.size.toLocaleString()),
      node('p','Checks refer to published data. A missing parent or location may have been withheld.'),items,next);
    const ids=[...records.keys()];
    function addProfiles() {
      const start=items.children.length;
      for (const id of ids.slice(start,start+20)) {
        const p=personBy.get(id), rel=relatives(id), events=vitalPlaces.get(id);
        const notes=[];
        if (!rel.father.length) notes.push('father unrecorded');
        if (!rel.mother.length) notes.push('mother unrecorded');
        if (!events?.birth.length) notes.push('birth place missing');
        if (!events?.death.length) notes.push('death place missing');
        if (!p.external_id) notes.push('no external profile linked');
        const count=records.get(id).size;
        const li=node('li');
        li.append(personLink(id),' · ',anchor('records.html?person='+encodeURIComponent(id),
          count.toLocaleString()+(count===1?' matching citation':' matching citations')+' here · all records'));
        if (notes.length) li.append(' · '+notes.join(', '));
        items.append(li);
      }
      next.hidden=items.children.length>=ids.length;
      if (start) items.children[start]?.querySelector('a')?.focus();
    }
    next.type='button';next.onclick=addProfiles;
    addProfiles();return checks;
  }
  return {menu,update,audit};
};

/* Make the printed study map navigable without loading a second catalogue. */
(() => {
  'use strict';
  const figure=document.querySelector('.study-locator'),svg=figure?.querySelector('.place-map');
  if(!svg)return;
  const {node,anchor,field,select,fold}=window.GenealogyReader;
  const marks=[...svg.querySelectorAll('circle[data-place]')];
  const areas=[...svg.querySelectorAll('path[data-boundary]')];
  const legend=figure.querySelector('.boundary-key');
  const people=[...document.querySelectorAll('.study-links>.study-links-group:first-child>.record-list>li')];
  const label=m=>m.querySelector('title').textContent;
  const profiles=m=>m.dataset.members?m.dataset.members.split(',').map(n=>people[Number(n)]).filter(Boolean):[];
  const frame=node('div',null,'study-map-frame');
  const controls=node('div',null,'study-map-controls');
  const inspect=node('div',null,'study-map-selection');
  const choice=select([['','Choose a place'],...marks.map((m,i)=>[String(i),label(m)])]);
  const scale=node('output');scale.setAttribute('aria-label','Study map magnification');
  function action(title,fn) {
    const b=node('button',title);b.type='button';b.onclick=fn;return b;
  }
  const [left,top,width,height]=svg.getAttribute('viewBox').trim().split(/\s+/).map(Number);
  const clamp=(n,lo,hi)=>Math.max(lo,Math.min(hi,n));
  const radii=marks.map(m=>Number(m.getAttribute('r')));
  // County readings and source notebooks label the most represented places. Work in screen pixels
  // so labels remain the same size in the enlarged map and at every zoom.
  const notebook=!!figure.closest('.source-notebook');
  const labelled=!!figure.closest('#county-study')||notebook;
  const names=labelled?marks.map((m,i)=>{
    const name=document.createElementNS(svg.namespaceURI,'text');
    name.setAttribute('class','county-map-label');
    name.setAttribute('aria-hidden','true');
    name.textContent=label(m).split(',')[0].trim().slice(0,32);
    svg.append(name);
    return {m,i,name,count:profiles(m).length};
  }).sort((a,b)=>b.count-a.count):[];
  function drawLabels(){
    if(!names.length)return;
    const pixel=Math.max(width/(svg.clientWidth||620),height/(svg.clientHeight||400))/z;
    const occupied=[];
    for(const {m,i,name} of names){
      const cx=Number(m.getAttribute('cx')),cy=Number(m.getAttribute('cy'));
      const gap=5+radii[i]/(z*pixel);
      const extent=gap+name.textContent.length*7.4;
      const dx=(cx-x)/pixel,dy=(cy-y)/pixel;
      const sign=dx>0?-1:1;
      const a=dx+(sign<0?-extent:gap),b=dx+(sign<0?-gap:extent);
      if(occupied.length>=20||Math.abs(dy)>height/(2*z*pixel)-8||
        Math.abs(dx)>width/(2*z*pixel)||occupied.some(([l,r,t])=>a<r&&l<b&&Math.abs(t-dy)<17)){
        name.setAttribute('display','none');continue;
      }
      occupied.push([a,b,dy]);
      name.removeAttribute('display');
      name.setAttribute('text-anchor',sign<0?'end':'start');
      name.setAttribute('x',cx+sign*gap*pixel);
      name.setAttribute('y',cy+4*pixel);
      name.setAttribute('font-size',12*pixel);
      name.setAttribute('stroke-width',3*pixel);
    }
  }
  const minus=action('−',()=>zoom(z/1.5)),plus=action('+',()=>zoom(z*1.5));
  minus.setAttribute('aria-label','Zoom study map out');
  plus.setAttribute('aria-label','Zoom study map in');
  const fit=action('Fit',()=>zoom(1,left+width/2,top+height/2));
  let z=1,x=left+width/2,y=top+height/2;
  function zoom(value,cx=x,cy=y){
    z=clamp(value,1,32);
    const w=width/z,h=height/z;
    x=clamp(cx,w/2,960-w/2);y=clamp(cy,h/2,480-h/2);
    svg.setAttribute('viewBox',[x-w/2,y-h/2,w,h].join(' '));
    scale.textContent=Math.round(z*100)+'%';
    minus.disabled=z===1;plus.disabled=z===32;
    marks.forEach((m,i)=>m.setAttribute('r',radii[i]/z));
    drawLabels();
  }
  controls.append(minus,fit,plus,scale);
  let drag;
  svg.addEventListener('pointerdown',e=>{
    if(e.button!==0||e.target.closest('circle'))return;
    const box=svg.getBoundingClientRect();
    drag={id:e.pointerId,startX:e.clientX,startY:e.clientY,x,y,scale:width/(box.width*z)};
    if(!e.target.closest('[data-boundary]'))svg.setPointerCapture(e.pointerId);
  });
  svg.addEventListener('pointermove',e=>{
    if(!drag||drag.id!==e.pointerId)return;
    if(!svg.hasPointerCapture(e.pointerId)){
      if(Math.hypot(e.clientX-drag.startX,e.clientY-drag.startY)<5)return;
      svg.setPointerCapture(e.pointerId);
    }
    zoom(z,drag.x-(e.clientX-drag.startX)*drag.scale,drag.y-(e.clientY-drag.startY)*drag.scale);
  });
  for(const event of ['lostpointercapture','pointerup','pointercancel'])svg.addEventListener(event,()=>{drag=null;});
  svg.setAttribute('role','group');svg.setAttribute('tabindex','0');
  svg.setAttribute('aria-description','Arrow keys pan the map, plus and minus zoom. Home fits the study.');
  svg.addEventListener('keydown',e=>{
    if(e.key==='+'||e.key==='=')plus.click();
    else if(e.key==='-')minus.click();
    else if(e.key==='Home'||e.key==='0')fit.click();
    else if(e.key==='ArrowRight')zoom(z,x+width/(8*z));
    else if(e.key==='ArrowLeft')zoom(z,x-width/(8*z));
    else if(e.key==='ArrowUp')zoom(z,x,y-height/(8*z));
    else if(e.key==='ArrowDown')zoom(z,x,y+height/(8*z));
    else return;
    e.preventDefault();
  });
  function show(mark){
    inspect.replaceChildren();
    choice.value=mark?String(marks.indexOf(mark)):'';
    for(const m of marks)m.setAttribute('aria-pressed',String(m===mark));
    for(const area of areas)area.classList.toggle('selected',marks[Number(area.dataset.boundary)]===mark);
    if(!mark)return;
    zoom(z,Number(mark.getAttribute('cx')),Number(mark.getAttribute('cy')));
    const link=anchor(mark.dataset.place,label(mark));
    inspect.append(link);
    if(mark.classList.contains('broad'))inspect.append(node('p','Only a broad location is recorded.','meta'));
    if(notebook){
      inspect.append(node('p',mark.dataset.members?'A record for this person mentions the place.':
        'A linked study mentions the place.','meta'));
      return;
    }
    const matching=profiles(mark);
    if(!matching.length){
      inspect.append(node('p','No person in this study has an event recorded here.','meta'));
      return;
    }
    const count=matching.length+' matching '+(matching.length===1?'profile':'profiles');
    const panel=node('div'),toggle=action('Show '+count,()=>{
      panel.hidden=!panel.hidden;
      toggle.textContent=(panel.hidden?'Show ':'Hide ')+count;
      toggle.setAttribute('aria-expanded',String(!panel.hidden));
      if(!panel.hidden)draw();
    });
    panel.hidden=true;toggle.setAttribute('aria-expanded','false');
    const search=node('input');search.type='search';
    const results=node('ul'),summary=node('p',null,'meta');
    summary.setAttribute('role','status');
    const more=action('More profiles',()=>{limit+=25;draw();});
    let limit=25;
    function draw(){
      const terms=fold(search.value).trim().split(/\s+/).filter(Boolean);
      const found=matching.filter(li=>terms.every(t=>fold(li.textContent+' '+(li.dataset.studyProfile||'')).includes(t)));
      results.replaceChildren(...found.slice(0,limit).map(li=>{const copy=li.cloneNode(true);copy.hidden=false;copy.removeAttribute('data-study-profile');return copy;}));
      summary.textContent=found.length+' of '+matching.length+' profiles';
      more.hidden=found.length<=limit;
    }
    search.oninput=()=>{limit=25;draw();};
    if(matching.length>1)panel.append(field('Find a matching profile',search),summary);
    panel.append(results,more);
    inspect.append(toggle,panel);
  }
  for(const mark of marks){
    mark.setAttribute('role','button');mark.setAttribute('tabindex','0');
    mark.setAttribute('aria-label',label(mark));mark.setAttribute('aria-pressed','false');
    const pick=()=>show(mark.getAttribute('aria-pressed')==='true'?null:mark);
    mark.addEventListener('click',pick);
    mark.addEventListener('keydown',e=>{
      if(e.key==='Enter'||e.key===' '){e.preventDefault();pick();}
    });
  }
  for(const area of areas)area.addEventListener('click',()=>{
    const mark=marks[Number(area.dataset.boundary)];
    show(mark.getAttribute('aria-pressed')==='true'?null:mark);
  });
  choice.onchange=()=>show(marks[choice.value]);
  svg.before(frame);
  frame.append(controls,svg);
  if(legend)frame.append(legend);
  frame.append(field(notebook?'Notebook location':'Study location',choice),inspect);
  if(window.HTMLDialogElement?.prototype.showModal){
    const enlarge=action('Enlarge map',()=>{
      const dialog=node('dialog',null,'study-map-dialog');
      dialog.setAttribute('aria-label',notebook?'Places in this notebook':'Places in this study');
      const close=action('Close map',()=>dialog.close());
      enlarge.replaceWith(close);
      dialog.append(frame);document.body.append(dialog);
      dialog.addEventListener('close',()=>{
        close.replaceWith(enlarge);figure.prepend(frame);dialog.remove();enlarge.focus();
      },{once:true});
      dialog.showModal();close.focus();
    });
    controls.append(enlarge);
  }
  if(labelled&&window.ResizeObserver)new ResizeObserver(drawLabels).observe(svg);
  zoom(1);
})();

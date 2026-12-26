/* Read the approved image and the editor's text without altering either. */
(() => {
  'use strict';
  const {node, field, anchor, select, download} = window.GenealogyReader;
  const range = (min,max,step,value) => {
    const input = node('input'); input.type='range';
    Object.assign(input,{min,max,step,value});
    return input;
  };
  function preview(view, row, trigger) {
    const heading=node('h2',row.title);
    const controls=node('div',null,'manuscript-controls');
    const viewport=node('div',null,'document-viewport');
    viewport.tabIndex=0;
    viewport.setAttribute('role','region');
    viewport.setAttribute('aria-label',row.title+' · Arrow keys pan, plus and minus zoom');
    const image=node('img');
    image.alt=row.title; image.draggable=false;
    const sheet=node('div',null,'document-sheet'),region=node('span',null,'document-region');
    region.hidden=true;region.setAttribute('aria-hidden','true');
    sheet.append(image,region);
    const brightness=range(40,180,5,100), contrast=range(50,300,5,100), scale=range(100,600,10,100);
    const minus=node('button','Zoom out'), plus=node('button','Zoom in');
    const reset=node('button','Fit width'), ink=node('button','Clean ink');
    const close=node('button','Close preview');
    const size=node('output');
    size.setAttribute('aria-label','Zoom percentage');
    let clean=false;
    function adjust() {
      ink.setAttribute('aria-pressed',String(clean));
      image.style.filter=(clean?'grayscale(1) contrast(1.6) ':'')+
        'brightness('+brightness.value+'%) contrast('+contrast.value+'%)';
    }
    function zoom(value) {
      const old=Number.parseFloat(sheet.style.width)||100;
      scale.value=value;
      const ratio=Number(scale.value)/old;
      const left=(viewport.scrollLeft+viewport.clientWidth/2)*ratio-viewport.clientWidth/2;
      const top=(viewport.scrollTop+viewport.clientHeight/2)*ratio-viewport.clientHeight/2;
      sheet.style.width=scale.value+'%';
      size.textContent=scale.value+'%';
      minus.disabled=scale.value===scale.min;
      plus.disabled=scale.value===scale.max;
      viewport.scrollLeft=left;
      viewport.scrollTop=top;
    }
    function fit() {
      zoom(100);
      viewport.scrollTop=0;
      brightness.value=contrast.value=100;
      clean=false; adjust();
    }
    minus.onclick=()=>zoom(Number(scale.value)-50);
    plus.onclick=()=>zoom(Number(scale.value)+50);
    scale.oninput=()=>zoom(scale.value);
    contrast.oninput=brightness.oninput=adjust;
    ink.onclick=()=>{clean=!clean;adjust();};
    reset.onclick=fit;
    close.onclick=()=>{view.replaceChildren();row.onClose?.();trigger.focus();};
    viewport.onkeydown=e=>{
      if (e.key==='+'||e.key==='=') plus.click();
      else if (e.key==='-') minus.click();
      else if (e.key==='0') fit();
      else if (e.key==='Escape') close.click();
      else return;
      e.preventDefault();
    };
    let origin;
    viewport.onpointerdown=e=>{
      if (e.pointerType==='touch'||e.button!==0) return;
      origin={x:e.clientX+viewport.scrollLeft,y:e.clientY+viewport.scrollTop};
      viewport.setPointerCapture(e.pointerId);
    };
    viewport.onpointermove=e=>{
      if (!origin || !viewport.hasPointerCapture(e.pointerId)) return;
      viewport.scrollLeft=origin.x-e.clientX;
      viewport.scrollTop=origin.y-e.clientY;
    };
    viewport.onlostpointercapture=()=>{origin=null;};
    if (typeof HTMLDialogElement !== 'undefined' && HTMLDialogElement.prototype.showModal) {
      const expand=node('button','Expand image');
      expand.onclick=()=>{
        const dialog=node('dialog',null,'document-expanded');
        const back=node('button','Return to reading');
        dialog.setAttribute('aria-label',row.title);
        document.body.append(dialog);
        const top=viewport.scrollTop,left=viewport.scrollLeft;
        expand.replaceWith(back);
        dialog.append(controls,viewport);
        const restore=()=>{
          if(!dialog.isConnected)return;
          dialog.close();
          back.replaceWith(expand);
          view.append(controls,viewport);
          dialog.remove();
          expand.focus();
        };
        back.onclick=restore;
        dialog.oncancel=e=>{e.preventDefault();restore();};
        dialog.onkeydown=e=>{
          if(e.key==='Escape'){e.preventDefault();e.stopPropagation();restore();}
        };
        close.onclick=()=>{restore();view.replaceChildren();row.onClose?.();trigger.focus();};
        dialog.showModal();
        viewport.scrollTop=top;viewport.scrollLeft=left;
        back.focus();
      };
      controls.append(expand);
    }
    controls.append(minus,field('Zoom',scale),size,plus,ink,field('Brightness',brightness),
      field('Contrast',contrast),reset,anchor(row.url,'Open original'),close);
    viewport.append(sheet);
    view.replaceChildren(heading,controls,viewport);
    image.onerror=()=>{
      viewport.replaceChildren(node('p','Unable to display this image. Try opening the file.'));
      for (const c of [minus,plus,scale,ink,brightness,contrast,reset]) c.disabled=true;
    };
    image.src=row.url;
    fit();close.focus();view.scrollIntoView({block:'start'});
    return rect=>{
      region.hidden=!rect;
      if(!rect)return;
      Object.assign(region.style,{left:rect.x+'%',top:rect.y+'%',width:rect.w+'%',height:rect.h+'%'});
      const centre=()=>{
        viewport.scrollLeft=region.offsetLeft+(region.offsetWidth-viewport.clientWidth)/2;
        viewport.scrollTop=region.offsetTop+(region.offsetHeight-viewport.clientHeight)/2;
      };
      if(image.complete)centre();else image.onload=centre;
    };
  }
  window.GenealogyReader.preview=preview;
  const copies=[...document.querySelectorAll('a[data-copy]')].filter(a=>/\.(png|jpe?g|gif|avif|webp)$/i.test(a.pathname));
  const blocks=[...document.querySelectorAll('[data-reading="transcription"]')];
  const raw=window.GENEALOGY_TRANSCRIPTION||blocks.map(b=>b.textContent).join('');
  if (!copies.length && !raw) return;
  const workspace=node('div',null,'manuscript');
  const viewer=node('div');
  viewer.dataset.documentViewer='';
  viewer.className='manuscript-view';
  const reading=node('div',null,'manuscript-reading');
  workspace.append(viewer,reading);
  const guided=document.querySelector('[data-guided-passage]');
  if(document.querySelector('.published-copy'))workspace.hidden=true;
  else if(guided)guided.append(workspace);
  else (blocks.at(-1)||copies.at(-1)?.parentNode||document.querySelector('[data-annotation-source],.transcription-hero'))?.after(workspace);
  copies.forEach(a=>{
    const button=node('button','Inspect image');
    button.setAttribute('aria-label','Inspect image · '+a.textContent);
    button.onclick=()=>{
      const item=a.closest('.published-copy');
      if(item){item.append(workspace);workspace.hidden=false;}
      preview(viewer,{title:a.textContent,url:a.getAttribute('href'),onClose:()=>{
        if(item)workspace.remove();
      }},button);
    };
    a.after(' ',button);
  });
  if (!raw) return;

  // The published reading remains selectable in full. Step through a local
  // passage using character offsets so spelling, punctuation and gaps survive.
  const stepsPattern=/[\p{L}\p{M}\p{N}][\p{L}\p{M}\p{N}'’\-\u2010-\u2014]*/gu;
  const steps=[...raw.matchAll(stepsPattern)];
  if (!steps.length) return;
  const details=node('details');
  details.append(node('summary','Examine the transcription'));
  details.open=!!guided;
  reading.append(details);
  const controls=node('div',null,'manuscript-controls');
  const previous=node('button','Previous'), next=node('button','Next step');
  const mode=select([['word','Word'],['line','Line']]);
  const scale=range(100,250,10,140), group=node('button','Colour letter groups');
  const slider=range(1,steps.length,1,1);
  const caption=node('p',null,'reader-count');
  caption.setAttribute('role','status');
  const fragment=node('p',null,'passage');
  const nearby=node('div',null,'manuscript-steps');
  const save=node('button','Download reading');
  save.onclick=()=>download('transcription.txt',raw,'text/plain;charset=utf-8');
  controls.append(field('Step by',mode),previous,field('Position',slider),next,field('Text size',scale),group);
  details.append(controls,fragment,caption,nearby,save);
  const lines=[...raw.matchAll(/[^\r\n]+/g)].filter(m=>m[0].trim());
  let position=0,color=false;
  function draw(index) {
    const items=mode.value==='word' ? steps:lines;
    position=Math.max(0,Math.min(index,items.length-1));
    const current=items[position];
    slider.max=items.length;slider.value=position+1;
    previous.disabled=position===0;
    next.disabled=position===items.length-1;
    group.disabled=current[0].length>1024;
    group.setAttribute('aria-pressed', String(color && !group.disabled));
    caption.textContent=(mode.value==='word'?'Word ':'Line ')+(position+1)+' of '+items.length;
    const target=node('mark',current[0]);
    if (color && current[0].length <= 1024) {
      const clusters=current[0].match(/(?:\P{M}\p{M}*){1,2}/gu)||[];
      target.replaceChildren(...clusters.map(part=>node('span',part)));
    }
    const from=items[Math.max(0,position-4)].index;
    const to=items[position+5]?.index ?? raw.length;
    fragment.replaceChildren(raw.slice(from,current.index),target,raw.slice(current.index+current[0].length,to));
    nearby.replaceChildren();
    const first=Math.max(0,Math.min(position-3,items.length-7));
    for (let i=first;i<Math.min(first+7,items.length);i++) {
      const value=items[i][0];
      const button=node('button',(i+1)+' · '+(value.length>38 ? value.slice(0,37)+'…':value));
      if (i===position) button.setAttribute('aria-current','step');
      button.onclick=()=>{draw(i);nearby.querySelector('[aria-current]').focus();};
      nearby.append(button);
    }
  }
  previous.onclick=()=>draw(position-1);
  next.onclick=()=>draw(position+1);
  group.onclick=()=>{color=!color;draw(position);};
  scale.oninput=()=>{fragment.style.fontSize=scale.value+'%';};
  mode.onchange=()=>{
    const word=mode.value==='word';
    const offset=(word?lines:steps)[position].index;
    const index=word ? steps.findIndex(m=>m.index>=offset) : lines.findLastIndex(m=>m.index<=offset);
    draw(Math.max(0,index));
  };
  slider.oninput=()=>draw(Number(slider.value)-1);
  if (document.querySelector('.transcription-hero')) {
    // Index complete words once so a large set of people does not re-scan the transcript.
    const fold=s=>s.normalize('NFC').toLowerCase();
    const words=steps.map(m=>fold(m[0]));
    const occurrences=new Map();
    words.forEach((word,index)=>{
      if(!occurrences.has(word))occurrences.set(word,[]);
      occurrences.get(word).push(index);
    });
    const matches=value=>{
      const tokens=[...value.matchAll(stepsPattern)].map(m=>fold(m[0]));
      const first=occurrences.get(tokens[0])||[];
      return tokens.length<2?first:first.filter(i=>tokens.every((token,j)=>token===words[i+j]));
    };
    const visit=index=>{
      details.open=true;
      mode.value='word'; draw(index);
      slider.focus({preventScroll:true});
      details.scrollIntoView({block:'center'});
    };
    for(const tag of document.querySelectorAll('[data-check-spelling]')){
      const name=tag.textContent,results=matches(name);
      if(!results.length){tag.after(node('small','No matching words'));continue;}
      let i=0;
      const button=node('button',results.length===1?'See in text':'See in text · '+results.length);
      button.setAttribute('aria-label','Find '+name+' in the transcription');
      button.onclick=()=>{
        visit(results[i]);
        button.textContent='In text · '+(i+1)+' of '+results.length;
        i=(i+1)%results.length;
      };
      tag.after(button);
    }
    const search=node('input');search.type='search';
    const find=node('form',null,'manuscript-controls');
    const submit=node('button','Find next'),count=node('span');
    count.setAttribute('role','status');
    find.append(field('Find words in the text',search),submit,count);
    details.insertBefore(find,controls);
    search.oninput=()=>{count.textContent='';};
    find.onsubmit=e=>{
      e.preventDefault();
      const indexes=matches(search.value);
      if(!indexes.length){count.textContent='No matching words';return;}
      const offset=(mode.value==='word'?steps:lines)[position].index;
      const j=indexes.findIndex(i=>steps[i].index>offset);
      const hit=j<0?0:j;
      count.textContent=(hit+1)+' of '+indexes.length+' matches';
      visit(indexes[hit]);
    };
  }
  draw(0);scale.oninput();
  if (copies.length) viewer.addEventListener('focusin',()=>{details.open=true;},{once:true});
})();

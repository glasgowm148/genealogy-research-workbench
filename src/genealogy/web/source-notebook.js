/* One on-demand, self-contained register per public profile. */
'use strict';
window.GenealogySourceNotebook = (body,rows,{node,anchor,fold,read,root}) => {
  function button(title,click){
    const b=node('button',title);b.type='button';b.onclick=click;return b;
  }
  function passage(target,row,text){
    const source=node('div',null,'notebook-passage');
    const controls=node('div',null,'notebook-controls');
    const label=node('label'),large=node('input');
    large.type='checkbox';
    label.append(large,' Enlarge');
    large.onchange=()=>source.classList.toggle('notebook-large',large.checked);
    const guide=node('select');
    guide.setAttribute('aria-label','Reading guide');
    guide.add(new Option('Original — no guide',''));
    const lines=text.split(/\r\n?|\n/);
    // Keep long registers as text nodes. Only the active line needs markup.
    const offsets=[];
    let start=0;
    for(const [i,line] of lines.entries()){
      if(line.trim()){
        offsets.push([start,start+line.length]);
        guide.add(new Option((i+1)+'. '+line.trim().slice(0,64),String(offsets.length-1)));
      }
      start+=line.length+1;
    }
    const original=lines.join('\n');
    source.textContent=original;
    guide.onchange=()=>{
      if(!guide.value){source.textContent=original;source.scrollTop=0;return;}
      const [a,b]=offsets[Number(guide.value)];
      const mark=node('mark',original.slice(a,b));
      source.replaceChildren(original.slice(0,a),mark,original.slice(b));
      source.scrollTop=mark.offsetTop-source.clientHeight/3;
    };
    controls.append(guide,label);
    source.tabIndex=0;source.setAttribute('role','region');
    source.setAttribute('aria-label',row.kind+' · '+row.title);
    target.append(node('strong',row.kind),controls,source);
  }
  function entry(row){
    const item=node('li'),details=node('details');
    const summary=node('summary',[row.date,row.title].filter(Boolean).join(' · '));
    const links=node('p',null,'reader-links');
    links.append(anchor(root+row.url,'Source record'));
    if(row.reading)links.append(anchor(root+row.reading,'Guided reading'));
    details.append(summary,node('p',row.source,'meta'),links);
    const target=node('div');
    details.append(target);
    async function show(){
      if(!details.open||details.hasAttribute('aria-busy'))return;
      details.setAttribute('aria-busy','true');
      try{
        target.replaceChildren();
        if(row.passage)passage(target,row,await read(row.passage,value=>typeof value==='string'));
        for(const [path,name] of row.copies||[]){
          const link=anchor(root+path,name);
          if(/\.(?:png|jpe?g|webp|avif|gif)$/i.test(path)){
            const image=node('img');image.alt='';image.loading='lazy';image.src=link.href;
            link.prepend(image);
          }
          target.append(link);
        }
        details.removeEventListener('toggle',show);
      }catch{
        target.replaceChildren(node('p','The reading could not be loaded. Close and reopen this record to try again.'));
      }finally{details.removeAttribute('aria-busy');}
    }
    details.addEventListener('toggle',show);
    item.append(details);return item;
  }
  const search=node('input'),status=node('p',null,'meta'),list=node('ol'),bar=node('div',null,'notebook-controls');
  search.type='search';search.placeholder='Source, title, place or date';
  search.setAttribute('aria-label','Search the source notebook');
  status.setAttribute('role','status');
  const size=24;
  let matches=rows,start=0;
  const back=button('Previous records',()=>render(start-size)),next=button('Next records',()=>render(start+size));
  function render(offset){
    start=offset;
    const end=Math.min(start+size,matches.length);
    status.textContent=matches.length?`Showing ${start+1}–${end} of ${matches.length}`:'No records match.';
    list.start=start+1;
    list.replaceChildren(...matches.slice(start,end).map(entry));
    back.disabled=start===0;next.disabled=end===matches.length;
    bar.hidden=matches.length<=size;
  }
  search.oninput=()=>{
    const query=fold(search.value.trim());
    matches=rows.filter(r=>fold([r.title,r.date,r.source].join(' ')).includes(query));
    render(0);
  };
  bar.append(back,next);
  body.replaceChildren(search,status,bar,list);
  render(0);
};

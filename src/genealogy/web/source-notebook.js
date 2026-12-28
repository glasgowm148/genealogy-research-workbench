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
  function entry(row, open, section){
    const item=node('li'),details=node('details');
    if(section)item.append(node('h4',section,'notebook-group'));
    const summary=node('summary',[row.date,row.title].filter(Boolean).join(' · '));
    const links=node('p',null,'reader-links');
    links.append(anchor(root+row.url,'Source record'));
    if(row.reading)links.append(anchor(root+row.reading,'Guided reading'));
    details.append(summary,node('p',[row.collection,row.source].filter(Boolean).join(' · '),'meta'),links);
    const target=node('div');
    details.append(target);
    for(const [key,title] of [['findings','Related findings'],['claims','Related claims']]){
      if(!row[key]?.length)continue;
      const context=node('div',null,'notebook-evidence');
      context.append(node('strong',title));
      for(const [path,label] of row[key])context.append(anchor(root+path,label));
      details.append(context);
    }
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
    item.append(details);
    if (open) details.open=true;
    return item;
  }
  const search=node('input'),clear=button('Clear notebook search',()=>{
    search.value='';
    filter();
    search.focus();
  }),status=node('p',null,'meta'),list=node('ol'),bar=node('div',null,'notebook-controls');
  const filters=node('div',null,'notebook-controls');
  function menu(label, options) {
    const el = node('select');
    el.setAttribute('aria-label',label);
    for (const [key,title] of options) el.add(new Option(title,key));
    el.onchange=filter;
    filters.append(el);
    return el;
  }
  const collections = [...new Set(rows.map(row=>row.collection).filter(Boolean))].sort();
  const collection = collections.length>1 ? menu('Source type', [
    ['','All source types'], ...collections.map(value=>[value,value])
  ]) : null;
  const kinds = [
    ['passage','With text',row=>row.passage], ['reading','With guided readings',row=>row.reading],
    ['copies','With public copies',row=>row.copies?.length], ['citation','Citations only',row=>!row.passage&&!row.copies?.length]
  ].filter(([, , check])=>rows.some(check) && !rows.every(check));
  const format = kinds.length ? menu('Available material', [['','All records'], ...kinds]) : null;
  const order=collection?menu('Notebook order',[['','By date'],['type','Group by source type']]):null;
  const together=node('input');
  together.type='checkbox';
  if(rows.length>1){
    const label=node('label');
    label.append(together,' Read together');
    filters.append(label);
    together.onchange=()=>{size=together.checked?8:24;render(Math.floor(start/size)*size);};
  }
  search.type='search';search.placeholder='Source, title, place or date';
  search.setAttribute('aria-label','Search the source notebook');
  clear.hidden=true;
  search.oninput=filter;
  status.setAttribute('role','status');
  let size=24;
  let matches=rows,start=0;
  const back=button('Previous records',()=>render(start-size)),next=button('Next records',()=>render(start+size));
  function render(offset){
    start=offset;
    const end=Math.min(start+size,matches.length);
    status.textContent=matches.length?`Showing ${start+1}–${end} of ${matches.length}`:'No records match.';
    list.start=start+1;
    // Short notebooks open directly into the first reading. A long
    // register stays closed until the reader asks for an individual record.
    const batch = matches.slice(start,end);
    const first = batch.find(row=>row.passage || row.copies?.length);
    list.replaceChildren(...batch.map((row,i)=>{
      const group=order?.value==='type' && (!i || batch[i-1].collection!==row.collection);
      return entry(row,together.checked || matches.length<=size && row===first,group ? row.collection : '');
    }));
    back.disabled=start===0;next.disabled=end===matches.length;
    bar.hidden=matches.length<=size;
  }
  function filter(){
    clear.hidden=!search.value;
    const terms=fold(search.value).split(/\s+/).filter(Boolean);
    const check=kinds.find(([key])=>key===format?.value)?.[2];
    matches=rows.filter(row=>{
      if ((collection?.value && collection.value!==row.collection) || (check && !check(row))) return false;
      const text=fold([row.title,row.date,row.source,row.collection,row.kind].join(' '));
      return terms.every(term=>text.includes(term));
    });
    if(order?.value==='type')matches.sort((a,b)=>a.collection.localeCompare(b.collection));
    render(0);
  }
  bar.append(back,next);
  const searchBox=node('div',null,'notebook-search');
  searchBox.append(search,clear);
  body.replaceChildren(searchBox,...(filters.childElementCount?[filters]:[]),status,bar,list);
  render(0);
};

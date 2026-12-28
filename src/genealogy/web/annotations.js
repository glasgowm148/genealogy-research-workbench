/* A reader's local copy of explicit text, image and identity associations.
   The published transcript and source record are never changed. */
(() => {
  'use strict';
  const LIMIT=5000000;
  const coords=['x','y','w','h'];
  function string(value,required=false) {
    if (value==null && !required) return '';
    if (typeof value!=='string'||(required&&!value.trim())) throw Error('Supply the original wording and a distinct ID for each line.');
    return value;
  }
  function list(value) {
    if (value==null) return [];
    if (!Array.isArray(value)) throw Error('People and claims must be lists.');
    return value.map(s=>string(s,true).trim());
  }
  function page(value) {
    if (value==null) return 1;
    if (!Number.isSafeInteger(value)||value<1) throw Error('Choose a positive whole page number.');
    return value;
  }
  function rectangle(value) {
    if (value==null) return null;
    const {x,y,w,h}=value;
    if (![x,y,w,h].every(Number.isFinite)||x<0||y<0||w<=0||h<=0||x+w>100||y+h>100) {
      throw Error('Set all four percentages to a region inside the image, or leave all four blank.');
    }
    return {x,y,w,h};
  }
  function assetURL(value) {
    const url=string(value).trim();
    if (!url) return '';
    if (/[\\\x00-\x1f]/.test(url)||/^\/\//.test(url)) throw Error('Choose a local image path or an HTTP(S) address.');
    const u=new URL(url,'https://example.invalid/');
    if (!['http:','https:'].includes(u.protocol)||u.username||u.password) throw Error('Choose a local image path or an HTTP(S) address.');
    return url;
  }
  function normalise(data) {
    if (!Array.isArray(data?.lines)||data.lines.length>25000) throw Error('Expected a list of up to 25,000 annotated lines.');
    const ids=new Set();
    const lines=data.lines.map(l=>{
      const id=string(l?.id,true);
      if (ids.has(id)) throw Error('Each line needs a unique ID.');
      ids.add(id);
      if(l.uncertain!=null&&typeof l.uncertain!=='boolean') throw Error('Use true or false for an uncertain reading.');
      return {id,text:string(l.text,true),modern:string(l.modern),note:string(l.note),people:[...new Set(list(l.people))],
        claims:list(l.claims),page:page(l.page),rect:rectangle(l.rect),uncertain:!!l.uncertain};
    });
    return {lines,image:{url:assetURL(data.image?.url),page:page(data.image?.page),
      requires_copy:data.image?.requires_copy===true},modified_at:string(data.modified_at)};
  }
  function unpack(data,id) {
    if(data?.schema_version!==3||!data.documents||!Object.hasOwn(data.documents,id))
      throw Error('Choose a version 3 annotation file for this exact source ID.');
    return normalise(data.documents[id]);
  }
  function pack(data,id) {
    return {schema_version:3,exported_at:new Date().toISOString(),documents:{[id]:normalise(data)}};
  }
  if(typeof module!=='undefined'&&module.exports){
    module.exports={normalise,rectangle,unpack,pack,assetURL};return;
  }
  const host=document.querySelector('[data-annotation-source]');
  if(!host)return;
  const id=host.dataset.annotationSource;
  const {node,anchor,field,select,download,storage,loadScript,root,peek}=window.GenealogyReader;
  const key='annotations:'+id;
  const trigger=(label,fn,style)=>{
    const button=node('button',label,style);button.type='button';button.onclick=fn;return button;
  };
  const box=node('details',null,'source-workshop');
  box.open=host.hasAttribute('data-expanded');
  box.append(node('summary','Read together'));
  const status=node('p',null,'annotation-status');
  status.setAttribute('role','status');
  const message=s=>{status.textContent=s;};
  const toolbar=node('div',null,'reader-links annotation-toolbar');
  const layout=node('div',null,'annotation-layout');
  const panes={};
  const switches=node('div',null,'annotation-switches');
  function choose(key) {
    for (const [name,pane] of Object.entries(panes)) {
      pane.button.setAttribute('aria-pressed',String(name===key));
      pane.box.classList.toggle('active',name===key);
    }
  }
  function pane(key,title) {
    const part=node('section',null,'annotation-pane');
    part.id='annotation-'+key;
    const switcher=trigger(title,()=>choose(key));
    switcher.setAttribute('aria-controls',part.id);
    switches.append(switcher);
    part.append(node('h3',title));layout.append(part);
    panes[key]={box:part,button:switcher};
    return part;
  }
  const media=pane('image','Record'),text=pane('text','Text & evidence'),links=pane('links','People & claims');
  choose('text');
  box.append(toolbar,status,switches,layout);
  host.append(box);
  const publicPeople=new Map([...document.querySelectorAll('[data-source-person]')].map(a=>[
    a.dataset.sourcePerson,{title:a.textContent,href:a.getAttribute('href')}
  ]));
  const transcript=window.GENEALOGY_TRANSCRIPTION||[...document.querySelectorAll('[data-reading="transcription"]')].map(n=>n.textContent).join('');
  const supplied=transcript.split(/\r?\n/).filter(t=>t.trim());
  const separate=supplied.length>25000||transcript.length>1000000;
  const original=()=>normalise({lines:(separate?[]:supplied).map((text,i)=>({
    text,id:'reading-'+(i+1),page:1
  }))});
  if(separate)box.append(node('p','This long transcript is available in the reading controls. Add selected passages here to keep the local copy small.','meta'));
  let data,selected='',offset=0,highlight=null,attached=null,objectURL='',previewPage=1;
  const saved=storage.get(key,null);
  try{data=saved?normalise(saved):original();}
  catch{data=original();message('The stored copy could not be read. Showing the published wording.');}
  if(!status.textContent)message(saved?'Local annotations loaded.':'Start with the published text or add an explicit reading. Edits stay in this browser.');
  const lines=node('ol',null,'annotation-lines'),selection=node('div',null,'annotation-selection');
  const previous=trigger('Previous lines',()=>{offset-=20;render();});
  const next=trigger('Next lines',()=>{offset+=20;render();});
  const mode=select([['original','Original wording'],['modern','Modern interpretation'],['both','Both readings']]);
  const controls=node('div',null,'reader-links');
  mode.onchange=()=>render();
  controls.append(field('Text mode',mode),trigger('Add an explicit text line',()=>edit()));
  const paging=node('div',null,'reader-links');
  paging.append(previous,next);
  text.append(controls,lines,paging,selection);
  const recordLinks=node('div'),lineLinks=node('div');
  links.append(lineLinks,node('h4','Record associations'),recordLinks);
  for (const [pid,person] of publicPeople) recordLinks.append(personRow(pid,person,true));
  if(!publicPeople.size) recordLinks.append(node('p','No named people on this page of the record.'));
  const assessments=[...document.querySelectorAll('.reference-assessment')];
  if(assessments.length){
    const group=node('details');group.append(node('summary','Assertions and assessments'));
    for(const article of assessments)group.append(article.cloneNode(true));
    links.append(group);
  }
  function personRow(pid,person,include) {
    const row=node('p');
    if(person){
      row.append(anchor(person.href,person.title),' ',peek('person',person.href.replace(/^\.\.\//,''),person.title));
      if(include)row.append(node('span',pid,'annotation-id'));
    }else row.append(node('span',pid+' · No public match'));
    return row;
  }
  let peopleIndex;
  async function peopleFor(ids) {
    if(ids.every(id=>publicPeople.has(id)))return publicPeople;
    if(!peopleIndex){
      const source=await loadScript('data/site-data','GENEALOGY_SITE_DATA',v=>Array.isArray(v?.people));
      peopleIndex=new Map(publicPeople);
      for(const p of source.people){
        const url=source.site?.people_urls?.[p.id];
        if(!url)continue;
        const info={title:p.display_name||p.names?.[0]?.value||p.id,href:root+url};
        peopleIndex.set(p.id,info);
        if(p.external_id&&!publicPeople.has(p.external_id)){
          peopleIndex.set(p.external_id,peopleIndex.has(p.external_id)?null:info);
        }
      }
    }
    return peopleIndex;
  }
  async function describe(line) {
    lineLinks.replaceChildren(node('h4','Selected passage'));
    if(!line)return;
    const guests=node('div');
    lineLinks.append(guests);
    if(!line.people.length) guests.append(node('p','No explicit person link assigned.'));
    if(line.claims.length){
      const items=node('ul');
      for(const claim of line.claims)items.append(node('li',claim));
      lineLinks.append(node('h4','Claims supported by this reading'),items);
    }
    if(!line.people.length)return;
    try{
      const index=await peopleFor(line.people);
      for(const pid of line.people)guests.append(personRow(pid,index.get(pid),false));
    }catch{guests.append(node('p','Public people index unavailable. '+line.people.join(', ')));}
  }

  function showLine(line) {
    selected=line?.id||'';
    for(const b of lines.querySelectorAll('button'))b.setAttribute('aria-pressed',String(b.dataset.line===selected));
    selection.replaceChildren();
    describe(line);
    if(line){
      const position=data.lines.indexOf(line)+1;
      selection.append(node('strong','Line '+position+' · Page '+line.page));
      if(line.uncertain)selection.append(node('p','Uncertain reading. Check the original image.','note'));
      if(line.note)selection.append(node('p',line.note));
      if(line.rect){
        selection.append(node('p',line.page===previewPage?'Image region recorded.':'Show page '+line.page+' to see its region.'));
      }
      selection.append(trigger('Edit this annotation',()=>edit(line)));
      if(line.people.length||line.claims.length)selection.append(trigger('See people and claims',()=>choose('links'),'annotation-mobile'));
    }
    highlight?.(line?.page===previewPage?line.rect:null);
  }
  function render(){
    lines.replaceChildren();
    const count=data.lines.length;
    offset=Math.min(Math.max(0,offset),Math.max(0,Math.floor((count-1)/20)*20));
    lines.start=offset+1;
    if(!count)lines.append(node('li','No transcription supplied. Add a line from the record.','meta'));
    for(const line of data.lines.slice(offset,offset+20)){
      const item=node('li'),b=trigger('',()=>showLine(line));
      b.dataset.line=line.id;
      if(mode.value!=='modern')b.append(node('span',line.text));
      if(mode.value!=='original')b.append(node('span',line.modern||'No modern interpretation.','annotation-modern'));
      if(line.uncertain)b.append(node('span','Uncertain','meta'));
      item.append(b);lines.append(item);
    }
    paging.hidden=count<=20;previous.disabled=offset===0;next.disabled=offset+20>=count;
    const choice=data.lines.slice(offset,offset+20).find(l=>l.id===selected)||data.lines[offset];
    showLine(choice);
  }
  function save(next,focusID,confirmation){
    data=normalise({...next,modified_at:new Date().toISOString()});
    selected=focusID||data.lines[0]?.id||'';
    offset=Math.floor(Math.max(0,data.lines.findIndex(l=>l.id===selected))/20)*20;
    message(storage.set(key,data)?confirmation:'Browser storage is unavailable or full. Export this copy before leaving.');
    render();
  }
  function edit(existing){
    const line=existing||{},dialog=node('dialog',null,'annotation-editor'),form=node('form');
    const heading=node('h2',existing?'Edit annotation':'Add an explicit annotation');
    heading.id='annotation-title';dialog.setAttribute('aria-labelledby',heading.id);
    const inputs={};
    const add=(key,label,value,type='textarea',parent=form)=>{
      const input=node(type==='textarea'?'textarea':'input');
      inputs[key]=input;input.name=key;
      if(type!=='textarea')input.type=type;
      if(type==='checkbox')input.checked=!!value;
      else input.value=value??'';
      parent.append(field(label,input));return input;
    };
    add('text','Original wording',line.text).required=true;
    add('modern','Modern interpretation',line.modern);
    add('people','Linked people (exact public IDs, separated by commas)',line.people?.join(', '),'text');
    if(publicPeople.size){
      const choices=select([['','Choose someone'],...[...publicPeople].map(([pid,p])=>[pid,p.title+' · '+pid])]);
      choices.onchange=()=>{
        if(choices.value)inputs.people.value=[...new Set([...inputs.people.value.split(',').map(x=>x.trim()).filter(Boolean),choices.value])].join(', ');
        choices.value='';
      };
      form.append(field('Add a person named in the record',choices));
    }
    add('claims','Claims supported (one per line)',line.claims?.join('\n'));
    add('page','Page number',line.page||previewPage,'number').min='1';
    const fieldset=node('fieldset');
    fieldset.append(node('legend','Image region in percentages (optional)'));
    for(const [key,label] of [['x','Left'],['y','Top'],['w','Width'],['h','Height']]){
      Object.assign(add(key,label,line.rect?.[key],'number',fieldset),{min:0,max:100,step:'any'});
    }
    form.append(fieldset);
    add('note','Reading or letterform note',line.note);
    add('uncertain','Mark the reading as uncertain',line.uncertain,'checkbox');
    const feedback=node('p',null,'annotation-error');
    feedback.setAttribute('role','alert');
    const actions=node('div',null,'reader-links'),submit=node('button','Save annotation');
    submit.type='submit';
    actions.append(submit,trigger('Cancel',()=>dialog.close()));
    if(existing)actions.append(trigger('Delete line',()=>{
      if(!window.confirm('Delete this line from the local copy?'))return;
      const lines=data.lines.filter(l=>l!==line);
      save({...data,lines},lines[Math.max(0,data.lines.indexOf(line)-1)]?.id,'Line deleted from the local copy.');
      dialog.close();
    }));
    form.append(feedback,actions);
    form.onsubmit=async e=>{
      e.preventDefault();submit.disabled=true;
      try{
        const value=k=>inputs[k].value.trim();
        const rect=coords.some(k=>value(k))?Object.fromEntries(coords.map(k=>[k,inputs[k].valueAsNumber])):null;
        const row={id:line.id||'line-'+Date.now().toString(36),text:inputs.text.value,modern:inputs.modern.value,
          people:value('people').split(',').map(v=>v.trim()).filter(Boolean),claims:value('claims').split('\n').map(v=>v.trim()).filter(Boolean),
          page:inputs.page.valueAsNumber,rect:rectangle(rect),note:inputs.note.value,uncertain:inputs.uncertain.checked};
        const index=await peopleFor(row.people);
        if(!dialog.open)return;
        const unknown=row.people.find(pid=>!index.get(pid));
        if(unknown)throw Error('Choose an unambiguous public person ID. Check “'+unknown+'”.');
        const lines=existing?data.lines.map(l=>l===existing?row:l):[...data.lines,row];
        save({...data,lines},row.id,'Annotation saved locally. The published text is unchanged.');
        dialog.close();
      }catch(error){feedback.textContent=error.message;}
      finally{submit.disabled=false;}
    };
    dialog.append(heading,form);dialog.onclose=()=>dialog.remove();
    document.body.append(dialog);dialog.showModal();
  }
  const importer=node('input');
  importer.type='file';importer.accept='.json,application/json';importer.hidden=true;
  importer.setAttribute('aria-label','Import annotation file');
  importer.onchange=async()=>{
    const file=importer.files[0];importer.value='';if(!file)return;
    try{
      if(file.size>LIMIT)throw Error('Choose an annotation file smaller than 5 MB.');
      const incoming=unpack(JSON.parse(await file.text()),id);
      const people=[...new Set(incoming.lines.flatMap(l=>l.people))];
      const index=await peopleFor(people);
      if(people.some(pid=>!index.get(pid)))throw Error('The file includes an unknown or ambiguous public person ID.');
      if(!confirm('Replace this browser’s annotations with '+incoming.lines.length+' lines for '+id+'?'))return;
      save(incoming,null,'Annotations imported. Review the selected reading before using it.');
      reference.value=data.image.url;pageInput.value=data.image.page;
      clearPreview();
    }catch(error){message(error instanceof SyntaxError?'That file is not valid annotation JSON.':error.message);}
  };
  function exportFile(){
    const copy=pack(data,id);
    if(attached&&!copy.documents[id].image.url){
      copy.documents[id].image={url:'assets/source-images/'+encodeURIComponent(attached.name),page:previewPage,requires_copy:true};
    }
    download('annotations-'+id.replace(/[^a-z0-9-]+/gi,'-').slice(0,72)+'.json',JSON.stringify(copy,null,2)+'\n');
    message('Exported annotations for '+id+'. The file contains text and image references only. Check for private details before sharing.');
  }
  toolbar.append(node('strong',id),trigger('Export annotations',exportFile),
    trigger('Import annotations',()=>importer.click()),importer,
    trigger('Restore published text',()=>{
      if(!confirm('Discard this browser’s annotations for this source?'))return;
      clearPreview();save(original(),null,'Published wording restored.');
      reference.value='';pageInput.value=1;
    }));

  // Attachments are opened only on request. Nothing in an imported JSON
  // file triggers an image fetch, an upload or a change to the public source.
  const viewer=node('div',null,'annotation-viewer');
  const reference=node('input'),pageInput=node('input'),attach=node('input');
  reference.type='text';reference.value=data.image.url;
  pageInput.type='number';pageInput.min=1;pageInput.value=data.image.page;
  attach.type='file';attach.accept='image/png,image/jpeg,image/gif,image/webp,image/avif,application/pdf';
  previewPage=data.image.page;
  function clearPreview(){
    highlight=null;viewer.replaceChildren();
    if(objectURL)URL.revokeObjectURL(objectURL);
    objectURL='';attached=null;
  }
  window.addEventListener('pagehide',event=>{if(!event.persisted)clearPreview();});
  function display(url,name,pdf,button){
    previewPage=page(Number(pageInput.value));
    highlight=null;
    if(pdf){
      const frame=node('object',null,'annotation-pdf');
      frame.type='application/pdf';frame.setAttribute('aria-label',name);
      frame.data=url.split('#')[0]+'#page='+previewPage;
      frame.append(node('p','Use the link below if your browser can’t display this PDF.'));
      const direct=anchor(frame.data,'Open PDF ↗');
      direct.rel='noopener noreferrer';direct.target='_blank';
      viewer.replaceChildren(frame,direct,trigger('Close document',()=>{clearPreview();button.focus();}));
    }else{
      highlight=window.GenealogyReader.preview(viewer,{title:name,url,onClose:clearPreview},button);
    }
    showLine(data.lines.find(l=>l.id===selected));
    choose('image');
  }
  function showFile(file,button){
    if(!file||!(/^(image\/(png|jpeg|gif|webp|avif)|application\/pdf)$/i.test(file.type))){
      message('Choose a PNG, JPG, GIF, WebP, AVIF or PDF file.');return;
    }
    if(file.size>50*1024*1024){message('Choose an image or PDF under 50 MB.');return;}
    page(Number(pageInput.value));clearPreview();
    attached=file;objectURL=URL.createObjectURL(file);
    display(objectURL,file.name,file.type==='application/pdf',button);
    message('Attached for this visit. You can keep the file in this browser or remove it at any time.');
  }
  attach.onchange=()=>{
    const file=attach.files[0];attach.value='';
    if(file)try{showFile(file,attach);}catch(error){message(error.message);}
  };
  function fileStore(action,file){
    return new Promise((resolve,reject)=>{
      if(!window.indexedDB){reject(Error('Local file storage is unavailable.'));return;}
      const request=indexedDB.open('genealogy-annotation-files',1);
      request.onupgradeneeded=()=>request.result.createObjectStore('attachments');
      request.onerror=()=>reject(request.error);
      request.onblocked=()=>reject(Error('Local file storage is busy.'));
      request.onsuccess=()=>{
        const db=request.result;
        try{
          const tx=db.transaction('attachments',action==='get'?'readonly':'readwrite');
          const store=tx.objectStore('attachments'),name=storage.key(key);
          const result=action==='put'?store.put(file,name):action==='delete'?store.delete(name):store.get(name);
          tx.oncomplete=()=>resolve(result.result);
          tx.onabort=()=>reject(tx.error||Error('The file could not be saved.'));
        }catch(e){reject(e);}
        finally{db.close();}
      };
    });
  }
  const manage=async(action,button)=>{
    if(action==='put'&&!attached){message('Attach a local file first.');return;}
    if(action==='delete'&&!confirm('Remove the stored attachment from this browser?'))return;
    try{
      const file=await fileStore(action,attached);
      if(action==='put')message('Saved the attachment in this browser for this record.');
      else if(action==='delete'){clearPreview();message('Removed the browser’s attachment.');}
      else if(file){showFile(file,button);message('Opened the attachment saved in this browser.');}
      else message('There is no saved file for this record.');
    }catch{message('Browser file storage is unavailable. Attach the file for this visit instead.');}
  };
  const manageFiles=node('div',null,'reader-links');
  for(const [action,label] of [['put','Keep in this browser'],['get','Open saved file'],['delete','Remove saved file']]){
    const b=trigger(label,()=>manage(action,b));manageFiles.append(b);
  }
  const options=node('details');
  const setImage=trigger('Set image reference',()=>{
    try{
      const image={url:assetURL(reference.value),page:page(Number(pageInput.value))};
      previewPage=image.page;
      save({...data,image},selected,'Image reference saved locally. The image itself is separate.');
      if(attached&&attached.type==='application/pdf')display(objectURL,attached.name,true,setImage);
    }catch(error){message(error.message);}
  });
  const showImage=trigger('View referenced image',()=>{
    try{
      const path=assetURL(reference.value);
      if(!path)throw Error('Enter an image location first.');
      const base=window.GenealogyReader.base;
      const target=new URL(path,base);
      if(target.protocol==='file:'&&(target.host!==base.host||!target.pathname.startsWith(base.pathname)))throw Error('Choose a file from the site or attach the file instead.');
      if(!['http:','https:','file:'].includes(target.protocol))throw Error('Choose an HTTP(S) link or attach the file.');
      if(!/\.(?:png|jpe?g|gif|webp|avif|pdf)$/i.test(target.pathname))throw Error('Choose a supported image or PDF path.');
      if(target.origin!==base.origin){
        if(!confirm('Load this file from '+target.origin+'? The host will receive a request.'))return;
        if(/\.pdf$/i.test(target.pathname)){
          const external=anchor(target.href,'View cited PDF ↗');
          external.target='_blank';external.rel='noopener noreferrer';clearPreview();
          viewer.append(external);return;
        }
      }
      page(Number(pageInput.value));clearPreview();
      display(target.href,'Referenced record',/\.pdf$/i.test(target.pathname),showImage);
    }catch(error){message(error.message);}
  });
  options.append(node('summary','Publishing an image with these annotations'),
    field('Image asset path or URL',reference),setImage,showImage,
    node('p','Export the image reference alongside the annotations. Keep permission to publish an image separate from permission to transcribe it.','meta'));
  for(const a of document.querySelectorAll('a[data-copy]')){
    const pdf=/\.pdf$/i.test(a.pathname);
    if(!pdf&&!/\.(png|jpe?g|gif|avif|webp)$/i.test(a.pathname))continue;
    const b=trigger((pdf?'View cited PDF':'View cited image')+' · '+a.textContent,()=>{
      try{
        page(Number(pageInput.value));clearPreview();
        display(a.href,a.textContent,pdf,b);
      }catch(error){message(error.message);}
    });
    media.append(b);
  }
  pageInput.onchange=()=>{
    try{
      previewPage=page(Number(pageInput.value));
      const frame=viewer.querySelector('object');
      if(frame)frame.data=frame.data.split('#')[0]+'#page='+previewPage;
      showLine(data.lines.find(l=>l.id===selected));
    }catch(error){message(error.message);}
  };
  media.append(viewer,field('Page shown',pageInput),field('Attach image or PDF',attach),manageFiles,options);
  render();
})();

/* Optional OpenStreetMap adapter for a reader who has explicitly requested online detail.
   Only a visible viewport on an HTTP(S) site may request tiles. The core build stays offline. */
(() => {
  'use strict';
  const tileUrl = key => 'https://tile.openstreetmap.org/' + key + '.png';
  const world=900, degrees=world/360;
  const northing=y=>Math.max(0,Math.min(1, .5-Math.asinh(Math.tan(
    Math.max(-85.05112878,Math.min(85.05112878,90-y/degrees))*Math.PI/180))/(2*Math.PI)));
  const latitude=y=>Math.atan(Math.sinh(Math.PI*(1-2*y)))*180/Math.PI;
  // The bundled overview is equirectangular. Transform the tile rows rather than moving
  // the public points, their cluster targets or the local fallback coastlines.
  function plan(box,width) {
    const tiles=[];
    if (!(box.w>0 && box.h>0 && width>0)) return tiles;
    const level=Math.min(18,Math.floor(Math.log2(width*world/(256*box.w))));
    for (let z=level;z>=6;z--) {
      const n=2**z;
      const left=Math.max(0,Math.floor(n*box.x/world)), right=Math.min(n,Math.ceil(n*(box.x+box.w)/world));
      const top=Math.floor(n*northing(box.y)), bottom=Math.ceil(n*northing(box.y+box.h));
      if ((right-left)*(bottom-top)>32) continue;
      for (let x=left;x<right;x++) for (let y=top;y<bottom;y++) {
        tiles.push({key:z+'/'+x+'/'+y, x:world*x/n, size:world/n, y,n});
      }
      break;
    }
    return tiles;
  }
  function drawTile(ctx,image,tile,box,width,height) {
    const x=(tile.x-box.x)*width/box.w,w=tile.size*width/box.w;
    const edge=i=>Math.round(((90-latitude((tile.y+i/256)/tile.n))*degrees-box.y)*height/box.h);
    for (let i=0;i<256;i+=8) {
      const top=edge(i),h=edge(i+8)-top;
      if (h>0) ctx.drawImage(image,0,i,256,8,Math.round(x),top,Math.round(x+w)-Math.round(x),h);
    }
  }
  if (typeof window==='undefined') {
    if (typeof module!=='undefined') module.exports={plan,drawTile};
    return;
  }
  window.GenealogyStreets = (host,sidebar) => {
    const svg=host.querySelector('.map-panel > svg');
    if (!svg) return;
    const {node,anchor}=window.GenealogyReader;
    const label=node('label',null,'street-option'), toggle=node('input');
    toggle.type='checkbox';toggle.id='r-map-tiles';toggle.autocomplete='off';
    const status=node('p',null,'street-status'),notice=node('p',null,'street-notice');
    status.id='r-tile-status';status.setAttribute('role','status');
    notice.id='street-disclosure';toggle.setAttribute('aria-describedby',notice.id);
    label.append(toggle,'Street-map detail (online)');
    sidebar.querySelector('#r-map-view-count').after(label,notice,status);
    if (!['http:','https:'].includes(location.protocol)) {
      toggle.disabled=true;
      notice.textContent='Street detail is available when the site is served over HTTP or HTTPS. The local map works offline.';
      return;
    }
    notice.textContent='OpenStreetMap receives the visible map area, your IP address and the site origin. The search text and records stay here.';
    const credit=node('div',null,'street-credit');
    credit.hidden=true;
    credit.append(anchor('https://www.openstreetmap.org/copyright','© OpenStreetMap contributors'));
    svg.after(credit);
    const layer=document.createElementNS('http://www.w3.org/2000/svg','foreignObject');
    layer.setAttribute('aria-hidden','true');layer.setAttribute('pointer-events','none');
    const canvas=node('canvas');layer.append(canvas);
    let box,enabled=false,timer,queue=[],tiles=[];
    const images=new Map(), pending=new Map(), failures=new Set();
    function paint() {
      if (!enabled || !box || !layer.isConnected) return;
      const ctx=canvas.getContext('2d');
      if (!ctx) {disable();status.textContent='Street detail is unavailable in this browser.';return;}
      ctx.clearRect(0,0,canvas.width,canvas.height);
      let missing=0,drawn=0;
      for (const tile of tiles) {
        const image=images.get(tile.key);
        if (image) {drawTile(ctx,image,tile,box,canvas.width,canvas.height);drawn++;}
        else if (failures.has(tile.key)) missing++;
      }
      credit.hidden=!drawn;
      status.textContent=!tiles.length?'Zoom in to see street detail.':
        missing?'Some street tiles are unavailable. The local map and points remain usable.':
        drawn<tiles.length?'Loading street detail…':'Street detail from OpenStreetMap. Locations retain their recorded precision.';
    }
    function load() {
      if (!enabled || host.hidden || document.hidden) return;
      while (queue.length && pending.size<4) {
        const key=queue.shift();
        if (pending.has(key) || images.has(key) || failures.has(key)) continue;
        const image=new Image();
        pending.set(key,image);
        image.crossOrigin='anonymous';image.referrerPolicy='origin';
        const finish=ok=>{
          image.onload=image.onerror=null;
          pending.delete(key);
          if (!enabled) return;
          if (tiles.some(t=>t.key===key)) {
            if (ok) images.set(key,image);else failures.add(key);
            paint();
          }
          load();
        };
        image.onload=()=>finish(true);image.onerror=()=>finish(false);
        image.src=tileUrl(key);
      }
    }
    function view(next) {
      box=next;clearTimeout(timer);queue=[];
      if (!enabled) return;
      if (host.hidden || document.hidden) {layer.remove();credit.hidden=true;return;}
      if (!layer.isConnected) svg.querySelector('image').after(layer);
      for (const [attr,value] of Object.entries({x:box.x,y:box.y,width:box.w,height:box.h}))
        layer.setAttribute(attr,value);
      canvas.width=svg.clientWidth;canvas.height=svg.clientHeight;
      tiles=plan(box,canvas.width);
      const keep=new Set(tiles.map(t=>t.key));
      for (const key of images.keys()) if (!keep.has(key)) images.delete(key);
      for (const key of failures) if (!keep.has(key)) failures.delete(key);
      paint();
      // Wait for panning to settle. Never load adjacent tiles or prefetch another zoom level.
      if (tiles.length) timer=setTimeout(()=>{queue=[...keep];load();},260);
    }
    function disable() {
      enabled=toggle.checked=false;clearTimeout(timer);
      queue=[];tiles=[];failures.clear();images.clear();layer.remove();credit.hidden=true;
      for (const image of pending.values()) {image.onload=image.onerror=null;image.removeAttribute('src');}
      pending.clear();canvas.width=canvas.height=0;status.textContent='';
    }
    host.addEventListener('mapviewport',event=>view(event.detail));
    toggle.addEventListener('change',event=>{
      if (!event.isTrusted || !toggle.checked) {disable();return;}
      enabled=true;
      if (box) view(box);
    });
    document.addEventListener('visibilitychange',()=>{if (enabled&&box) view(box);});
    window.addEventListener('pagehide',disable);
  };
})();

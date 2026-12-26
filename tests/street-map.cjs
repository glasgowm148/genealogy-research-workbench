'use strict';
const assert = require('node:assert/strict');
const {plan,drawTile} = require('../src/genealogy/web/street-map.js');

// A world view, invisible map and a viewport outside the projection must never request tiles.
assert.deepEqual(plan({x:0,y:0,w:900,h:450},900),[]);
assert.deepEqual(plan({x:450,y:225,w:.4,h:.2},0),[]);
for (const [x,y] of [[920,225],[-20,100],[750,0],[450,448]]) {
  assert.deepEqual(plan({x,y,w:.35,h:.2},1200),[]);
}
for (const [lon,lat] of [[0,0],[-4.1,55.7],[-124,-36.4],[178,84],[-179.99,25]]) {
  const box={x:(180+lon)*2.5-.15,y:(90-lat)*2.5-.1,w:.3,h:.2};
  const tiles=plan(box,900);
  assert(tiles.length && tiles.length<=32);
  assert.equal(new Set(tiles.map(t=>t.key)).size,tiles.length);
  let coversCenter=false;
  const image={};
  for (const tile of tiles) {
    const [z,x,y]=tile.key.split('/').map(Number);
    assert(z>=6 && z<=18 && x>=0 && x<2**z && y>=0 && y<2**z);
    assert(tile.x+tile.size>box.x && tile.x<box.x+box.w);
    drawTile({drawImage(img,x0,y0,w0,h0,sx,sy,sw,sh) {
      assert.equal(img,image);
      assert(x0>=0 && x0+w0<=256 && y0>=0 && y0+h0<=256 && sw>0 && sh>0);
      if (sx<=450 && sy<=300 && sx+sw>=450 && sy+sh>=300) {
        const ty=(1-Math.asinh(Math.tan(lat*Math.PI/180))/Math.PI)/2 * (2**z);
        assert(Math.abs((ty-y)*256-(y0+(300-sy)*h0/sh))<2);
        coversCenter=true;
      }
    }},image,tile,box,900,600);
  }
  assert(coversCenter);
}

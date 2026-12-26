'use strict';
const assert=require('node:assert/strict');
const {model,families}=require('../src/genealogy/web/catalogue-map.js');
const people=['Ada','Ben','Cal','Dee'].map(id=>({id})),records=people.map(p=>({p}));
const place=(id,x)=>({id,name:id,longitude:x,latitude:45});
const hollow=place('Hollow',7),hill=place('Hill',7),bay=place('Bay',9);
const addresses=({id})=>({
  Ada:[{place:hollow,kind:'Birth'},{place:hollow,kind:'Cited record'},{place:hill,kind:'Marriage'}],
  Ben:[{place:hollow,kind:'Birth'},{place:bay,kind:'Death'}],
  Cal:[{place:hill,kind:'Birth'}],
  Dee:[{kind:'No coordinates'}]
})[id];
const all=model(records,addresses,p=>p);
assert.equal(all.total,4);
assert.equal(all.mapped,3);
assert.equal(all.rows.length,3);
assert.equal(all.pins.length,2);
assert.equal(all.pins[0].people.size,3);
assert.equal(all.pins[0].places.size,2);
assert.deepEqual([...all.pins[0].kinds.get('Ada')],['Marriage','Birth','Cited record']);
const region=model(records.slice(0,2),addresses,p=>p&&p.id!=='Hill'?{id:'coast',name:'Coast'}:null);
assert.equal(region.mapped,2);
assert.equal(region.rows[0].people.size,2);
assert.equal(region.rows[0].longitude,8);  // Two locations, regardless of repeated events.
assert.equal(model([],addresses,p=>p).pins.length,0);
const links={
  Ada:[{id:'Ben',rank:2},{id:'Dee',rank:4},{id:'Cal',rank:3,label:'Documented'}],
  Cal:[{id:'Ada',rank:4},{id:'Ben',rank:0}],
  Ben:[{id:'Ben',rank:4},{id:'Ada',rank:2}]
};
const tree=families(all.pins[0].people,p=>links[p.id],(a,b)=>a.id.localeCompare(b.id));
assert.deepEqual(tree.map(x=>[x.p.id,x.depth]),[['Cal',0],['Ada',1],['Ben',2]]);
assert.equal(tree[1].label,'Documented');
assert.equal(tree[2].parent.id,'Ada');
console.log('Catalogue places, shared pins and visible family links passed');

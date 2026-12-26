'use strict';
const assert=require('node:assert/strict');
const {panels,forest}=require('../src/genealogy/web/reported-distances.js');
const groups=['a','b','c','d','e'].map(id=>({id,title:'Group '+id}));
const row=(from,to,reported_distance,compared_markers=37,status='possible')=>
  ({from,to,reported_distance,compared_markers,status});
const study={url:'study.html',groups,links:[
  row('a','b',0),row('b','c',3),row('a','c',2),row('d','e',4),
  row('b','d',6),row('d','b',5),row('a','d',1,37,'disproved'),
  row('a','b',10,111),row('a','b',null),row('b','missing',3),row('a','a',0)
]};
const [first,second,third]=panels([study,{url:'other.html',groups,links:[row('a','b',2)]}]);
assert.equal(first.lookup('b','a').distance,0);
assert.equal(first.lookup('c','d'),undefined);
assert.equal(first.lookup('b','d').conflict,true);
assert.equal(first.lookup('a','d').distance,null);
assert.equal(forest(first).components,2);
assert.deepEqual(forest(first).edges.map(e=>e.distance),[0,2,4]);
assert.equal(second.lookup('a','b').distance,10);
assert.equal(third.lookup('a','b').distance,2);
// Independently enumerate every three-edge tree on four groups, including ties.
for (let n=0;n<32;n++) {
  const links=['ab','ac','ad','bc','bd','cd'].map(([a,b],i)=>row(a,b,(n*(3+i)+i*i)%7));
  const [panel]=panels([{groups,links}]);
  let minimum=Infinity;
  for(let i=0;i<6;i++) for(let j=i+1;j<6;j++) for(let k=j+1;k<6;k++) {
    const edges=[links[i],links[j],links[k]],seen=new Set('a');
    for(let pass=0;pass<3;pass++) for(const e of edges)
      if(seen.has(e.from)||seen.has(e.to)) seen.add(e.from).add(e.to);
    if (seen.size===4) minimum=Math.min(minimum,edges.reduce((s,e)=>s+e.reported_distance,0));
  }
  assert.equal(forest(panel).edges.reduce((s,e)=>s+e.distance,0),minimum);
}

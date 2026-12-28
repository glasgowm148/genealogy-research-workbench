'use strict';
const assert = require('node:assert/strict');
const {analyse, combine, csv} = require('../src/genealogy/web/atlas-research.js');

const all=[], parents=new Map(), children=new Map(), partners=new Map(), dna=new Map();
function add(id,year,extra={}) {
  all.push({id,year,surname:'vale',p:{id,sex:'M',...extra}});
}
function parent(id,other,confidence='documented',kind='father') {
  const r={kind,confidence};
  if (!parents.has(id)) parents.set(id,[]);
  if (!children.has(other)) children.set(other,[]);
  parents.get(id).push({id:other,r});children.get(other).push({id,r});
}
add('elder',1700);
for(let i=1;i<=9;i++) {
  add('child'+i,1730+i);
  parent('child'+i,'elder');
}
add('young',1810,{death:1825});
add('adult',1810,{death:1826});
add('record',1830,{open_question:true,changes:[['parent','add','possible']]});
add('other',1832);
add('adopted',1840);
add('disputed',1845);
add('a',1890);
add('b',1891);
parent('adopted','elder','documented','adoptive_parent');
parent('record','elder','possible');
parent('disputed','elder');
parent('disputed','other');
parent('a','b');parent('b','a');
const research={record:{researched:true,latest:'1800-04-03',blocked:true},other:{researched:true,latest:'1789'}};
const h={data:{site:{atlas:{research},catalogue_surname:'Vale'}},fold:v=>v.toLowerCase(),
  vitalRecord:(p,kind)=>kind==='death'&&p.death?{kind,date:p.death}:undefined,
  year:value=>value==null?null:Number(value),firm:r=>r.confidence==='documented'};
const model=()=>analyse({all,parents,children,partners,dna,h});
const {sets,since}=model();
assert.deepEqual([...sets.get('father-uncertain')],['record','disputed']);
assert(sets.get('no-father').has('elder'));
assert(!sets.get('no-father').has('child1'));
assert.deepEqual([...sets.get('died-young')],['young']);
assert(!sets.get('no-spouse').has('young'));
assert(sets.get('no-children').has('adult'));
assert.equal(sets.get('line-gap').size,10);
assert.equal(sets.get('line-placed').size,0);
dna.set('child3','published branch');
const placed=model();
assert.equal(placed.sets.get('line-placed').size,10);
assert.equal(placed.sets.get('line-gap').size,0);
for(const id of ['record','adopted','disputed','a','b'])assert(!placed.sets.get('line-placed').has(id));
since('1800-04-03');
for(const key of ['new','update','decide','blocked'])assert.deepEqual([...sets.get(key)],['record']);
since('1800-04-04');
assert.equal(sets.get('new').size,0);
const marks=new Set(['researched','decide']);
assert.deepEqual([...combine(sets,marks,'all').keys()],['record']);
assert.deepEqual([...combine(sets,marks,'any').keys()],['record','other']);
assert.equal(combine(sets,new Set(),'any'),null);
assert.equal(csv([['+name','a"b',null]]),'"\'+name","a""b",""\r\n');

const {familyLeads}=require('../src/genealogy/web/atlas-research.js');
const {descendants}=require('../src/genealogy/web/family-graph.js');
{
  const people=[
    ['head',1800], ['same place',1770], ['too young',1784], ['too old',1744],
    ['too early',1768,1798], ['later death',1774,1799], ['different surname',1772],
    ['known parent',1770], ['known child',1828], ['no date',null], ['elsewhere',1771]
  ];
  const factors=new Map(people.map(([id,birth,death])=>[id,{
    n:{id,p:{id,sex:'M'},surname:id==='different surname'?'kent':'vale',country:'Fableland'},
    birth,death,fathers:[],target:true
  }]));
  const places=new Map([['quay',{name:'Quay, Fableland'}],['mill',{name:'Mill, Fableland'}]]);
  const h={fold:v=>v.toLowerCase(),regionOfPlace:()=> 'Fableland',placeBy:places,
    preferredEvents:p=>[{kind:'birth',place_id:p.id==='elsewhere'?'mill':'quay'}]};
  const source={h,children:new Map([['head',[{id:'known child'}]]]),partners:new Map(),
    parents:new Map([['head',[{id:'known parent'}]],['known child',[{id:'head'}]]])};
  const leads=familyLeads({facts:factors},source,descendants);
  const results=leads.filter({from:1800,to:1800,region:'Fableland',minimum:2,only:true});
  assert.deepEqual(results.map(x=>x.n.id),['head']);
  const matches=leads.suggest(results[0]);
  assert.deepEqual(matches.map(c=>c.id),['same place','later death']);
  assert.equal(matches[0].why,'same place (Quay, Fableland) · born 30 years earlier');
  assert.equal(leads.filter({from:1800,to:1800,minimum:3}).length,0);
  assert.equal(leads.filter({from:1800,to:1800,minimum:1,region:'Another'}).length,0);
}

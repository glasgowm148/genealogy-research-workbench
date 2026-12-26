'use strict';
const assert=require('node:assert/strict');
const {build,gedcom,translate}=require('../src/genealogy/web/catalogue-tree.js');
const set=(...args)=>new Set(args);
const ids=set('a','b','c','d','e','f','g','h');
const link=(child,parent,role='father',grade='documented',extra={})=>({child,parent,role,grade,...extra});
const edges=[
  link('a','b'),link('a','c','mother','possible'),link('a','b'),
  link('b','d'),link('e','b'),link('e','f','partner','documented',{other:true}),
  link('f','g','mother','disproved'),link('h','h'),link('h','outside')
];
const all=(m)=>m.visible('all').map(r=>r.id);
const family=build(ids,set('a','outside'),edges,{ancestors:'all'});
assert.deepEqual(family.included,set('a','b','c','d'));
assert.equal(family.chosen.get('a').parent,'b');
assert.deepEqual(family.alternatives.get('a').map(e=>e.parent),['c']);
assert.deepEqual(all(family),['c','d','b','a']);
assert.deepEqual(family.visible(0,set('d')).map(r=>r.id),['c','d','b']);
assert.deepEqual(family.visible('all',set('b'),set('d')).map(r=>r.id),['c','d']);
assert.deepEqual(build(ids,ids,edges,{parent:'mother'}).chosen.get('a').parent,'c');
assert.deepEqual(build(ids,ids,edges,{focus:'a',ancestors:1,evidence:'supported'}).included,set('a','b'));
assert.deepEqual(build(ids,set('b'),edges,{descendants:'all'}).included,set('a','b','e'));
const route=build(ids,set('a','f','h'),edges,{paths:true});
assert.deepEqual(route.included,set('a','b','e','f','h'));
assert.deepEqual(route.others.get('f'),['e']);
assert(!route.chosen.has('f'));
const loop=[link('a','b'),link('b','c'),link('c','a','mother','possible')];
const ring=build(ids,set('b'),loop,{ancestors:'all'});
assert.equal(ring.cycles.size,1);
assert.deepEqual(all(ring),['c','b','a']);
assert.equal(ring.alternatives.get('c')[0].parent,'a');
const people=new Map([...ids].map(id=>[id,{label:'Name '+id}]));
people.set('a',{label:'Ada @ Alder\n0 TRLR',birth:1751,birthLabel:'c. 1751',deathLabel:'between 1820 and 1825'});
const write=model=>gedcom(model.visible('all'),model,people);
const doc=write(family);
assert.equal((doc.match(/ INDI\r/g)||[]).length,4);
assert.equal((doc.match(/ FAM\r/g)||[]).length,2);
assert.equal((doc.match(/\r\n0 TRLR/g)||[]).length,1);
assert.match(doc,/1 NAME Ada @@ Alder 0 TRLR/);
assert.match(doc,/2 DATE ABT 1751/);
assert.match(doc,/1 NOTE Death recorded as between 1820 and 1825/);
assert.match(doc,/1 NOTE mother Name c \(possible\)/);
assert(!doc.includes('Name g'));
assert(!gedcom(family.visible(0),family,people).includes('1 FAMC'));
assert(!write(build(ids,ids,[link('a','b'),link('a','c')])).includes('1 FAMC'));
assert(!write(build(ids,ids,[link('a','b'),link('b','a')])).includes('1 FAMC'));
assert(!write(build(ids,ids,[link('a','b','mother','documented',{nonBirth:true})])).includes('1 FAMC'));
const couple=write(build(ids,ids,[link('a','b'),link('a','c','mother'),link('e','b'),link('e','c','mother')]));
assert.equal((couple.match(/ FAM\r/g)||[]).length,1);
assert.equal((couple.match(/1 FAMC/g)||[]).length,2);
const params=new URLSearchParams('first=Ada&last_scope=birth&lastScope=both&groupFamily=true&view=tree&gender=female&missingProfile=0');
translate(params);
assert.equal(params.get('last_scope'),'birth');
assert.equal(params.get('group_branch'),'1');
assert.equal(params.get('groupTree'),'1');
assert.equal(params.get('sex'),'F');
assert.equal(params.get('no_external'),'');
const range=new URLSearchParams('from=elsewhere&birth_from=1810&to=1830');
const legacy=translate(range);
assert.equal(range.has('year_from'),false);
assert.equal(legacy.includes('from'),false);
assert.equal(range.get('year_to'),'1830');
assert(legacy.includes('to'));
const dates=new URLSearchParams('from=1765&year_to=1814&to=1812');
translate(dates);
assert.equal(dates.get('year_from'),'1765');
assert.equal(dates.get('year_to'),'1814');
const shortcut=new URLSearchParams('original=1&missingFather=true');
assert(translate(shortcut).includes('original'));
assert.equal(shortcut.get('evidence'),'original');
assert.equal(shortcut.get('missing_father'),'1');
const deep=Array.from({length:12000},(_,i)=>String(i));
const large=build(new Set(deep),set('0'),deep.slice(1).map((id,i)=>link(String(i),id)),{ancestors:'all'});
assert.equal(large.visible('all').at(-1).level,deep.length-1);

const geo=require('../src/genealogy/web/catalogue-filters.js');
const places=new Map([
  ['town',{id:'town',name:'Lantern, East, Fableland',parent_id:'parish'}],
  ['parish',{id:'parish',name:'Little Lantern, East',precision:'parish',parent_id:'county'}],
  ['county',{id:'county',name:'East Shire, Fableland',precision:'county',parent_id:'town'}]
]);
assert.deepEqual(geo.areas(places.get('town'),places),{county:'East Shire',parish:'Little Lantern'});
assert.equal(geo.areas({name:'East Quay, Fennwick, Inventia'},places).county,'Fennwick');
const point={latitude:0,longitude:179.99,name:'West Quay'};
const other={latitude:0,longitude:-179.99,name:'East Quay'};
assert(geo.km(point,other)>2&&geo.km(point,other)<2.3);
assert.equal(geo.km(point,point),0);
const normalise=s=>s.toLowerCase();
assert.equal(geo.centre([point,other],'quay',normalise),null);
assert.equal(geo.centre([point,other],'west quay',normalise),point);
assert.equal(geo.centre([point,other],'east',normalise),other);

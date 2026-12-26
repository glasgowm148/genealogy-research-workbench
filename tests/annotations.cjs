'use strict';
const assert = require('node:assert/strict');
const {normalise,pack,unpack,rectangle,assetURL} = require('../src/genealogy/web/annotations.js');

const record = 'fictional:quay';
const line = {id:'line-1', text:'<ship> & “Harbour”', modern:'A boat', people:['A','B','A'],
  claims:['Work at the quay'], note:'Faded letter', page:2, uncertain:true, rect:{x:20,y:80,w:80,h:20}};
const edited = normalise({lines:[line], image:{url:'assets/source-images/bay.jpg',page:2,requires_copy:true}});
assert.deepEqual(edited.lines[0].people,['A','B']);
assert.deepEqual(edited.lines[0].rect,line.rect);
assert.equal(edited.lines[0].text,line.text);
const file = JSON.parse(JSON.stringify(pack(edited,record)));
assert.equal(file.schema_version,3);
assert.deepEqual(unpack(file,record),edited);
assert.throws(()=>unpack(file,'other'),/exact source/);
assert.throws(()=>unpack({schema_version:2,documents:file.documents},record));
assert.throws(()=>unpack({schema_version:3,documents:{}},'constructor'));
assert.deepEqual(unpack(JSON.parse(JSON.stringify(pack(edited,'__proto__'))),'__proto__'),edited);
assert.throws(()=>normalise({lines:[line,line]}),/unique/);
assert.throws(()=>normalise({lines:new Array(25001).fill(line)}));
for(const patch of [{page:0},{page:1.2},{text:' '},{uncertain:'false'},{id:''},{claims:'text'},{people:[13]}]){
  assert.throws(()=>normalise({lines:[{...line,...patch}]}));
}
for(const bad of [{w:-4},{h:0},{x:NaN},{x:'1'},{y:undefined},{w:81},{h:21},{y:-1}]){
  assert.throws(()=>rectangle({...line.rect,...bad}));
}
for(const url of ['javascript:alert(1)','data:text/html,x','//example.invalid','file:///x','https://abc@example.invalid/path','\\\\server\\a.jpg']){
  assert.throws(()=>assetURL(url));
}
assert.equal(assetURL('https://example.invalid/a.pdf'),'https://example.invalid/a.pdf');
assert.equal(assetURL('images/test.png'),'images/test.png');
console.log('Source annotations retain separate readings and validate identity, geometry and asset paths.');

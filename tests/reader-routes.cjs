/* A redirect can keep a filter and incoming view state without accepting another destination. */
const assert = require('node:assert/strict');
const script = require.resolve('../src/genealogy/web/route.js');
function resolve(target, search, hash = '') {
  let result;
  const href = new URL(target, 'https://example.invalid/trees/').href;
  global.document = {querySelector: selector => {assert.equal(selector,'main a');return {href};}};
  global.location = {search, hash, replace: value => {result = new URL(value);}};
  try {
    delete require.cache[script];
    require(script);
  } finally {
    delete global.document; delete global.location;
  }
  return result;
}
const first = resolve('person-index.html?initial=A','?q=Ana&area=North&area=South');
assert.equal(first.searchParams.get('initial'),'A');
assert.equal(first.searchParams.get('q'),'Ana');
assert.deepEqual(first.searchParams.getAll('area'),['North','South']);
const override = resolve('catalogue.html?study=one&region=North','?study=two&url=//outside.invalid','#view=all');
assert.equal(override.origin,'https://example.invalid');
assert.equal(override.pathname,'/trees/catalogue.html');
assert.equal(override.searchParams.get('study'),'two');
assert.equal(override.searchParams.get('region'),'North');
assert.equal(override.hash,'#view=all');
assert.equal(resolve('sources.html#collection','?q=book').hash,'#collection');

const simpleMap = resolve('map.html','?q=Ada&person=person%3A1&from=1790&to=1850&country=North');
assert.equal(simpleMap.pathname,'/trees/map.html');
for(const filter of ['display=table','view=roots','missingLocation=1','firstName=Ada','year=1850']) {
  const specialist=resolve('map.html','?'+filter+'&tag=one&tag=two','#north');
  assert.equal(specialist.pathname,'/trees/advanced-map.html');
  assert.deepEqual(specialist.searchParams.getAll('tag'),['one','two']);
  assert.equal(specialist.hash,'#north');
}
assert.equal(resolve('records.html','?firstName=Ada').pathname,'/trees/records.html');

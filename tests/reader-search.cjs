// Exercise the worker's real message handler and its local fallback without a browser.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const file = require.resolve('../src/genealogy/web/search.js');
const prepare = require(file);
const pages = [{k:'page', t:'Harrow 1798', u:'branches.html'}];
const people = [
  {k:'person', t:'Iona Harrow', s:'b. 1798', u:'people/iona.html'},
  {k:'person', t:'Otis Harrow', u:'people/otis.html'},
];
const entries = [
  {k:'identity', ids:['person:iona','Harrow-1798'], names:['Iona Harrow','Ióna Hare'], u:people[0].u},
  {k:'record', t:'Recorded payment', q:'Harrow 1798', u:'references/payment.html'}
];
// A compact export may omit optional IDs or aliases for a person. Search
// should still index the title and attached record text.
people.push({k:'person', t:'Ada Fable', u:'people/ada.html'});
entries.push({k:'identity', u:'people/ada.html'});
const run = prepare([...people, ...pages, ...entries]);
const sources = {
  '../data/navigation.js': ['GENEALOGY_NAVIGATION', pages],
  '../data/search-index.js': ['GENEALOGY_SEARCH_INDEX', people],
  '../data/search-records.js': ['GENEALOGY_SEARCH_RECORDS', entries],
};
let reply;
const browser = {
  postMessage: msg => {reply = JSON.parse(JSON.stringify(msg));},
  importScripts(...names) {
    for (const name of names) {
      assert(Object.hasOwn(sources, name));
      const [key, data] = sources[name];
      browser.window[key] = data;
    }
  }
};
vm.runInNewContext(fs.readFileSync(file, 'utf8'), browser, {timeout:1500});
for (const [text, kinds, limit, total, url] of [
  ['HARROW-1798', [], 1, 3, people[0].u],
  ['person:iona', [], 10, 1, people[0].u],
  ['Iona Hare', [], 10, 1, people[0].u],
  ['Harrow', ['person'], 10, 2, people[0].u],
  ['Harrow', ['record'], 10, 1, entries[1].u],
  ['ZZZZ', [], 10, 0, undefined],
  ['---', [], 10, 0, undefined],
]) {
  const data = {text,kinds,limit,id:17};
  browser.onmessage({data});
  assert.deepEqual(reply, {id:17, ...run(data)});
  assert.equal(reply.total, total);
  assert.equal(reply.matches.length, Math.min(total,limit));
  assert.equal(reply.matches[0]?.u, url);
  assert(reply.matches.every(row => row.k !== 'identity'));
  assert.equal(Object.values(reply.counts).reduce((n,value)=>n+value,0),total);
}
const request = {text:'Harrow',kinds:['person'],limit:1,offset:1,id:18};
browser.onmessage({data:request});
assert.deepEqual(reply, {id:18, ...run(request)});
assert.deepEqual(reply.matches,[people[1]]);
assert.deepEqual(reply.counts,{person:2});
const compact = run({text:'Ada Fable', kinds:['person'], limit:10});
assert.equal(compact.total, 1);
assert.equal(compact.matches[0].u, 'people/ada.html');

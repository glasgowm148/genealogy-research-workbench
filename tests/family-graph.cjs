// Check the compact algorithms against plain graph traversal. No browser required.
'use strict';
const assert = require('node:assert/strict');
const {descendants, network, dependentPairs} = require('../src/genealogy/web/family-graph.js');

function reachable(links, start, threshold, oneWay) {
  const seen = new Set([start]);
  for (const id of seen) {
    for (const [child, parent, , score] of links) {
      if (score < threshold) continue;
      if (id === parent) seen.add(child);
      if (!oneWay && id === child) seen.add(parent);
    }
  }
  return seen;
}

function check(people, links) {
  const count = descendants(links);
  for (const {i} of people) assert.equal(count(i), reachable(links, i, 0, true).size - 1);
  const pairs = dependentPairs(links);
  for (const [i, [a,b]] of links.entries()) {
    const remaining = links.filter((_,j)=>j!==i);
    const side = reachable(remaining,a,0,false);
    assert.equal(pairs[i],side.has(b) ? 0 : side.size * reachable(remaining,b,0,false).size);
  }
  for (const threshold of [0, 1, 2, 3]) {
    const result = network(people, links, threshold);
    const groups = people.map(p => reachable(links, p.i, threshold, false));
    assert.equal(result.joined, groups.filter(group => group.size > 1).length);
    assert.equal(result.largest, Math.max(0, ...groups.map(group => group.size)));
    assert.equal(result.pairs, groups.reduce((sum, group) => sum + group.size - 1, 0) / 2);
    assert.equal(result.covered, new Set(links.filter(edge => edge[3] >= threshold).map(edge => edge[0])).size);
    for (const [i, group] of groups.entries()) {
      for (const {i: other} of people) {
        assert.equal(result.gain(i, other), group.has(other) ? 0 : group.size * groups[other].size);
      }
    }
  }
}

check([], []);
// Deterministically include repeated and competing links, loops, shared descendants and isolates.
let state = 73;
function random(limit) {
  state = (1664525 * state + 1013904223) >>> 0;
  return Math.floor(state / 2 ** 32 * limit);
}
const people = Array.from({length: 13}, (_, i) => ({i}));
for (let sample = 0; sample < 325; sample++) {
  const links = Array.from({length: random(35)}, () => [random(13), random(13), 'parent', random(4)]);
  check(people, links);
}

// The common linear case should not exhaust the call stack.
const chain = Array.from({length: 12000}, (_, i) => [String(i + 1), String(i)]);
assert.equal(descendants(chain)('0'), 12000);
const pairs = dependentPairs(chain);
assert.equal(pairs[0], 12000);
assert.equal(pairs[6000], 6000 * 6001);

/* Reachability and connected pairs in a public family graph. */
(() => {
  'use strict';
  function descendants(edges) {
    const children = new Map(), parents = new Map();
    for (const [child,parent] of edges) {
      if (!children.has(parent)) children.set(parent,new Set());
      if (!parents.has(child)) parents.set(child,new Set());
      children.get(parent).add(child);
      parents.get(child).add(parent);
    }
    // A single-parent forest can be summed once, leaves first. A competing
    // parent can introduce shared descendants, and a loop has no leaf. Count
    // reachable people exactly in those cases, visiting each at most once.
    const counts = new Map(), remaining = new Map(), queue = [];
    for (const id of parents.keys()) if (!children.has(id)) queue.push(id);
    for (const [id,kids] of children) remaining.set(id,kids.size);
    while (queue.length) {
      const id = queue.pop(), up = parents.get(id);
      if (!up || up.size !== 1) continue;
      const [parent] = up;
      counts.set(parent, (counts.get(parent)||0) + (counts.get(id)||0) + 1);
      remaining.set(parent,remaining.get(parent)-1);
      if (!remaining.get(parent)) queue.push(parent);
    }
    return id => {
      if (!remaining.get(id)) return counts.get(id)||0;
      const seen = new Set([id]);
      for (const member of seen) for (const kid of children.get(member)||[]) seen.add(kid);
      return seen.size-1;
    };
  }

  // Calculate connected groups for one threshold. An edge between different
  // groups would connect size(a) × size(b) previously unconnected pairs.
  function network(members, edges, threshold) {
    const roots = new Map(members.map(p => [p.i,p.i]));
    const sizes = new Map(members.map(p => [p.i,1]));
    const root = x => {
      while (roots.get(x) !== x) {
        roots.set(x, roots.get(roots.get(x)));
        x = roots.get(x);
      }
      return x;
    };
    const covered = new Set();
    for (const [child,parent,,score] of edges) {
      if (score < threshold) continue;
      covered.add(child);
      let a = root(child), b = root(parent);
      if (a === b) continue;
      if (sizes.get(a) < sizes.get(b)) [a,b] = [b,a];
      sizes.set(a, sizes.get(a)+sizes.get(b));
      sizes.delete(b);
      roots.set(b,a);
    }
    const gain = (a,b) => root(a) === root(b) ? 0 : sizes.get(root(a))*sizes.get(root(b));
    let largest = 0, joined = 0, pairs = 0;
    for (const n of sizes.values()) {
      largest = Math.max(largest,n);
      if (n>1) joined += n;
      pairs += n*(n-1)/2;
    }
    return {covered:covered.size, components:sizes.size, largest, joined, pairs, gain};
  }

  // Count pairs disconnected by removing each individual working link.
  // A bridge splits its component in two. An alternative path (including
  // another record of the same link) keeps every pair connected. Traverse
  // iteratively so long lines of descent do not exhaust the call stack.
  function dependentPairs(edges) {
    const vertices = new Map(), counts = new Array(edges.length).fill(0);
    function vertex(id) {
      if (!vertices.has(id)) vertices.set(id,{links:[], index:0, next:0, size:1});
      return vertices.get(id);
    }
    edges.forEach(([child,parent],edge) => {
      const a = vertex(child), b = vertex(parent);
      a.links.push([b,edge]); b.links.push([a,edge]);
    });
    let time = 0;
    for (const root of vertices.values()) {
      if (root.index) continue;
      const stack = [root], bridges = [];
      root.index = root.low = ++time;
      while (stack.length) {
        const v = stack[stack.length-1];
        if (v.next < v.links.length) {
          const [w,edge] = v.links[v.next++];
          if (edge === v.incoming) continue;
          if (w.index) v.low = Math.min(v.low,w.index);
          else {
            w.index = w.low = ++time;
            w.incoming = edge;
            stack.push(w);
          }
        } else {
          stack.pop();
          const parent = stack[stack.length-1];
          if (!parent) continue;
          parent.size += v.size;
          parent.low = Math.min(parent.low,v.low);
          if (v.low > parent.index) bridges.push(v);
        }
      }
      for (const v of bridges) counts[v.incoming] = v.size * (root.size-v.size);
    }
    return counts;
  }

  const graph = {descendants, network, dependentPairs};
  if (typeof module !== 'undefined' && module.exports) module.exports = graph;
  else window.GenealogyGraph = graph;
})();

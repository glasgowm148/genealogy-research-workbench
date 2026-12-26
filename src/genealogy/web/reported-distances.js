/* Summaries supplied by authors. No marker calls are collected or reconstructed. */
(() => {
  'use strict';
  const pairKey=(a,b)=>JSON.stringify([a,b].sort());
  function panels(studies) {
    const result=[];
    for (const study of studies) {
      const sizes=new Map(), groups=new Map(study.groups.map(g=>[g.id,g]));
      for (const link of study.links) {
        const {compared_markers:size,reported_distance:d}=link;
        if (!Number.isSafeInteger(size)||size<1||!Number.isSafeInteger(d)||d<0 ||
            link.from===link.to || !groups.has(link.from) || !groups.has(link.to)) continue;
        if (!sizes.has(size)) sizes.set(size,[]);
        sizes.get(size).push(link);
      }
      for (const [size,entries] of sizes) {
        const pairs=new Map(), used=new Set();
        for (const row of entries) {
          const key=pairKey(row.from,row.to);
          used.add(row.from);used.add(row.to);
          if (!pairs.has(key)) pairs.set(key,{a:row.from,b:row.to,rows:[]});
          pairs.get(key).rows.push(row);
        }
        for (const pair of pairs.values()) {
          const values=new Set(pair.rows.filter(e=>e.status!=='disproved'&&e.confidence!=='disproved').map(e=>e.reported_distance));
          pair.distance=values.size===1?[...values][0]:null;
          pair.conflict=values.size>1;
        }
        result.push({
          id:study.url+'@'+size,study,size,entries,groups:[...groups.values()].filter(g=>used.has(g.id)),
          byId:groups,pairs,lookup:(a,b)=>pairs.get(pairKey(a,b)),
        });
      }
    }
    return result;
  }

  // Kruskal's algorithm returns a forest when the reported comparisons
  // do not join every group. Unknown and contradictory cells stay out.
  function forest(panel) {
    const parent=new Map(panel.groups.map(g=>[g.id,g.id]));
    function root(id) {
      while (parent.get(id)!==id) {
        parent.set(id,parent.get(parent.get(id)));id=parent.get(id);
      }
      return id;
    }
    const edges=[];
    const ordered=[...panel.pairs.values()].filter(r=>r.distance!==null)
      .sort((a,b)=>a.distance-b.distance || pairKey(a.a,a.b).localeCompare(pairKey(b.a,b.b),'en'));
    for (const entry of ordered) {
      const a=root(entry.a),b=root(entry.b);
      if (a===b) continue;
      parent.set(a,b);
      edges.push(entry);
    }
    return {edges,components:parent.size-edges.length};
  }
  const api={panels,forest};
  if (typeof module!=='undefined' && module.exports) module.exports=api;
  else window.GenealogyDistances=api;
})();

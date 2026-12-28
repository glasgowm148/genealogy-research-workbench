/* Compare the same birth cohort and link thresholds over real publications. */
(() => {
  'use strict';
  const {node, select, field, download, saveQuery} = window.GenealogyReader;
  const {networks, history} = window.GENEALOGY_COHORTS;
  const levels = ['Working links', 'Probable or stronger', 'Documented only'];
  const inks = ['#955730', '#1f706b', '#374b86'];
  const ratio = (n, d) => d ? Math.round(n / d * 1000) / 10 : null;
  const measures = {
    links:['Parent links', v => v.links],
    assessed:['Links assessed (%)', v => ratio(v.assessed, v.links)],
    covered:['People with a parent (%)', v => ratio(v.covered, v.people)],
    joined:['Joined to relatives (%)', v => ratio(v.joined, v.people)],
    largest:['Largest connected group', v => v.largest],
    pairs:['Connected pairs (%)', v => ratio(v.pairs * 2, v.people * (v.people - 1))],
    components:['Groups including singletons', v => v.components]
  };
  const dates = Object.keys(networks.series).sort();
  const format = n => n == null ? '—' : n.toLocaleString();
  function chart(rows, lines, label) {
    const values = rows.flatMap(row => lines.map(i => row.measures[i])).filter(n => n != null);
    if (!values.length || rows.length < 2) return null;
    const svg = (tag, attrs, value) => {
      const n = document.createElementNS('http://www.w3.org/2000/svg',tag);
      for (const [k,v] of Object.entries(attrs)) n.setAttribute(k,String(v));
      if (value != null) n.textContent = value;
      return n;
    };
    const figure = svg('svg', {viewBox:'0 0 680 218', role:'img','aria-label':label + '. Values in the table below.'});
    const high = label.includes('%') ? 100 : Math.max(2,Math.ceil(Math.max(...values)/2)*2);
    const x = i => 85 + i * 550 / (rows.length - 1);
    const y = n => 183 - 161 * n / high;
    for (const n of [0, high/2, high]) {
      figure.append(svg('line',{x1:85,x2:635,y1:y(n),y2:y(n),stroke:'#c8cfbf'}),
                    svg('text',{x:75,y:y(n)+5,'text-anchor':'end'},format(n)));
    }
    figure.append(svg('text',{x:85,y:207},rows[0].date),
                  svg('text',{x:635,y:207,'text-anchor':'end'},rows.at(-1).date));
    for (const l of lines) {
      let path = '', gap = true;
      const layer = svg('g', {fill:inks[l]});
      rows.forEach(({measures, date}, i) => {
        const v = measures[l];
        if (v == null) {gap = true; return;}
        const point = svg('circle',{cx:x(i),cy:y(v),r:3});
        point.append(svg('title',{},date+' · '+levels[l]+' · '+format(v)));
        layer.append(point);
        path += (gap ? 'M' : 'L') + x(i) + ',' + y(v);
        gap = false;
      });
      figure.append(svg('path',{d:path,stroke:inks[l],'stroke-width':2.5,fill:'none',
                                'stroke-dasharray':['2 5','9 5','none'][l]}), layer);
    }
    return figure;
  }

  window.GenealogyHistory = (target, era, line) => {
    if (!dates.length) return () => {};
    const params = new URLSearchParams(location.search);
    const section = node('details',null,'publication-history');
    section.id = 'catalogue-history';
    const summary = node('summary','Catalogue coverage history');
    const controls = node('div', null, 'reader-filters');
    function menu(name, label, options) {
      const el = select(options);
      el.name = name;
      if (options.some(([v]) => params.get(name) === v)) el.value = params.get(name);
      controls.append(field(label, el));
      return el;
    }
    const cohort = menu('historyCohort','History cohort',[
      ['fixed','Same people as the current publication'],['selected','Selected cutoff at each publication']]);
    const metric = menu('historyMetric','Measure',Object.entries(measures).map(([k,[name]]) => [k,name]));
    const toggles = levels.map((name,i) => {
      const el = node('input'); el.type = 'checkbox'; el.name = 'level' + i;
      el.checked = params.has('historyLevels') ? params.get('historyLevels').includes(String(i)) : i > 0;
      const label = field(name,el);
      label.prepend(el); label.style.color = inks[i]; controls.append(label);
      return el;
    });
    const status = node('p',null,'reader-count'); status.setAttribute('role','status');
    const plot = node('div',null,'history-plot');
    const tableView = node('details',null,'history-totals');
    const wrap = node('div',null,'table-wrap');
    const exportData = node('button','Download history'); exportData.type = 'button';
    tableView.append(node('summary','Publications as a table'),wrap);
    section.append(summary,controls,status,plot,tableView,exportData,
      node('p','Each point is a saved publication dated by its latest finding. Points are evenly spaced. A gap means the measure was unavailable. The fixed view starts again if the people included at this cutoff change.', 'meta'));
    target.append(section);
    function render(save = false) {
      const key = era.value || 'all', role = networks.lines.indexOf(line.value);
      const lines = [0,1,2].filter(i => toggles[i].checked);
      const [name, compute] = measures[metric.value];
      const rows = [];
      const start = networks.since[key];
      for (const date of dates) {
        if (cohort.value === 'fixed' && (!start || date < start)) continue;
        const sample = networks.series[date][key];
        const numbers = levels.map((_,i) => {
          if (!sample) return null;
          const values = sample[1 + role * levels.length + i];
          const data = Object.fromEntries(networks.columns.map((k,j) => [k,values[j]]));
          return compute({...data,people:sample[0]});
        });
        rows.push({date,people:sample?.[0] ?? null,measures:numbers});
      }
      const n = rows.filter(row => row.people != null).length;
      const label = [name,line.selectedOptions[0].textContent,era.selectedOptions[0].textContent].join(' · ');
      status.textContent = !lines.length ? 'Select a link threshold.' :
        label + ' · ' + (n === 1 ? 'One publication so far' : n + ' publications') +
        (history.length > dates.length ? ' · Earlier publications have no cohort counts.' : '');
      tableView.hidden = exportData.hidden = !lines.length || !n;
      plot.replaceChildren(); wrap.replaceChildren();
      if (lines.length && n) {
        const graphic = chart(rows, lines, label);
        if (graphic) plot.append(graphic);
        const table = node('table');
        table.append(node('caption',label));
        const tr = table.createTHead().insertRow();
        for (const name of ['Publication','People',...lines.map(i => levels[i])]) {
          const th = node('th',name); th.scope = 'col'; tr.append(th);
        }
        const body = table.createTBody();
        for (const {date,people,measures} of rows) {
          const tr = body.insertRow();
          const th = node('th',date); th.scope = 'row'; tr.append(th);
          for (const v of [people,...lines.map(i => measures[i])]) tr.insertCell().textContent = format(v);
        }
        wrap.append(table);
        exportData.onclick = () => download('coverage-history.json',JSON.stringify({
          measure:name,cohort:cohort.value,cutoff:key,line:line.value,
          publications:rows.map(({date,people,measures}) => ({date,people,
            values:Object.fromEntries(lines.map(i => [levels[i],measures[i]]))}))
        },null,2)+'\n');
      }
      if (save) saveQuery({historyMetric:metric.value,historyCohort:cohort.value,historyLevels:lines.join('') || 'none'});
    }
    section.open = ['historyMetric','historyCohort','historyLevels'].some(k => params.has(k));
    controls.onchange = () => render(true);
    section.ontoggle = () => {if (section.open) render();};
    return () => {if (section.open) render();};
  };
})();

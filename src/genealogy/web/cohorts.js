/* Calculations run only on the reader's public, site-relative data. */
(() => {
  'use strict';
  const host = document.querySelector('[data-cohorts]'), data = window.GENEALOGY_COHORTS;
  if (!host || !data?.people?.length) return;
  const {descendants, network, dependentPairs} = window.GenealogyGraph;
  const {node, field, select, anchor, saveQuery, fold, pager} = window.GenealogyReader;
  const people = data.people.map(([id,name,url,year,given,surname,sex,birth,death,external],i) =>
    ({id,name,url,year,given,surname,sex,birth,death,external,i}));
  const fmt = n => n.toLocaleString();
  const dated = p => p.name + (p.year ? ' · ' + p.year : '');
  const profile = i => anchor(people[i].url, dated(people[i]));
  const options = key => [...new Set(people.map(p => p[key]).filter(Boolean))]
    .sort((a,b) => a.localeCompare(b)).map(v => [v,v]);
  const params = new URLSearchParams(location.search);
  const controls = node('form', '', 'reader-filters');
  const fields = new Map();
  function input(key, label, choices) {
    const el = choices ? select(choices) : node('input');
    if (!choices) el.type = 'search';
    el.name = key;
    const old = params.get(key);
    if (old && (!choices || choices.some(([v]) => String(v) === old))) el.value = old;
    fields.set(key, el);
    controls.append(field(label, el));
    return el;
  }
  function listen(draw) {
    const reset = node('button', host.dataset.cohorts === 'findings' ? 'Clear progress filters' : 'Reset');
    reset.type = 'reset';
    controls.append(reset);
    controls.onsubmit = e => e.preventDefault();
    const refresh = () => {
      draw();
      const values = Object.fromEntries([...fields].map(([k,el]) => [k, el.value]));
      // An empty cutoff means all birth dates. Record that explicit choice
      // even on the findings page, where the initial cohort can be 1850.
      if (host.dataset.cohorts === 'findings' && !values.cutoff) values.cutoff = 'all';
      if (host.dataset.cohorts === 'statistics') values.gender = '';
      else Object.assign(values, {'priority-order':'','priority-kind':'',through:'',links:''});
      saveQuery(values);
    };
    controls.oninput = refresh;
    controls.onreset = e => {
      e.preventDefault();
      for (const el of fields.values()) {
        if (el.tagName === 'SELECT') el.selectedIndex = 0;
        else el.value = '';
      }
      refresh();
    };
    draw();
  }
  const summary = node('p', null, 'reader-count');
  summary.setAttribute('role','status');

  function statistics() {
    const century = p => p.year ? String(Math.floor(p.year / 100) * 100) + 's' : 'Undated';
    const periods = [...new Set(people.map(century))].sort((a,b) => a.localeCompare(b, undefined, {numeric:true}));
    const measures = [['given','First names'],['surname','Surnames'],['period','Birth centuries'],
      ['birth','Birth regions'],['death','Death regions'],['move','From birth to death']];
    const metric = input('measure','Explore',measures);
    const limits = periods.filter(v => v !== 'Undated').map(v => +v.slice(0,-1)+100);
    const era = input('century','Birth years',[['','All years'], ...limits.map(v => [v,'Before '+v]),
      ...periods.map(v => [v,v])]);
    era.id = 'names-century';
    if (params.has('gender') && !params.has('sex')) {
      params.set('sex', params.get('gender') === 'Unknown' ? '-' : params.get('gender'));
    }
    const sex = input('sex','Recorded sex',[['','All'], ...options('sex'),['-','Unrecorded']]);
    sex.id = 'names-gender';
    const surname = input('surname','Surname',[['','All surnames'], ...options('surname')]);
    const region = input('region','Born in',[['','All regions'], ...options('birth')]);
    const order = input('order','Order',[['','Most frequent'],['abc','A–Z']]);
    const bars = node('ol', '', 'cohort-bars'), selected = node('div', '', 'cohort-selected');
    const composition = node('div',null,'stat-composition'), figure = node('figure',null,'stat-share');
    const wheel = node('div',null,'stat-wheel'), centre = node('strong');
    const caption = node('figcaption');
    figure.id = 'names-pie'; wheel.append(centre); figure.append(wheel,caption); composition.append(figure,bars);
    const inks = ['#264d3e','#c0934f','#6a8362','#95634d','#5f8291','#b8aa76','#766483','#628c7b',
                  '#be8773','#6777a0','#93a767','#8e7156'];
    const heading = node('h3'), entries = node('ul', '', 'cohort-people');
    selected.append(heading, entries);
    let matched = [], groups = [], groupPage = 0;
    const names = pager('People in this group', showPeople);
    const pages = pager('Statistics groups', showGroups);
    const details = node('details',null,'stat-counts');
    const toggle = node('summary'), wrap = node('div',null,'table-wrap');
    const table = node('table',null,'statistics-detail'), title = node('caption');
    table.append(title);
    const headings = table.createTHead().insertRow(), body = table.createTBody();
    const label = node('th');
    for(const cell of [label,node('th','People'),node('th','Share')]){
      cell.scope='col';headings.append(cell);
    }
    const groupCounts = pager('Exact counts for this selection', showCounts);
    wrap.append(table);
    details.append(toggle,wrap,groupCounts.element);
    const method = node('details',null,'stat-about');
    method.append(node('summary','How these names are counted'),
      node('p','Each profile contributes its first recorded given name. The share uses everyone with a value for the selected measure after filtering. Grey shows the groups outside the current chart. The table includes names that occur only once.'));
    function pick(key,rows,control){
      const expand=control.getAttribute('aria-pressed')!=='true';
      for(const parent of [bars,body])for(const button of parent.querySelectorAll('button')){
        button.setAttribute('aria-pressed',String(expand&&button.dataset.group===key));
      }
      selected.hidden=!expand;
      if(!expand)return;
      heading.textContent=key+' · '+fmt(rows.length);
      matched=[...rows].sort((a,b)=>a.name.localeCompare(b.name));
      showPeople(0);
      selected.scrollIntoView({block:'nearest'});
    }
    function showCounts(page){
      const total=groups.reduce((sum,[,rows])=>sum+rows.length,0);
      const type=metric.value;
      const term={given:'First name',surname:'Surname',period:'Birth century',birth:'Birth region',death:'Death region',move:'Region pair'}[type];
      details.hidden=!total;
      method.hidden=type!=='given';
      toggle.textContent=type==='given'?'View all name counts':'View all counts';
      label.textContent=term;
      title.textContent=term+' counts for '+fmt(total)+' represented '+(total===1?'person':'people');
      body.replaceChildren();
      for(const [key,rows] of groups.slice(page*40,page*40+40)){
        const row=body.insertRow(),th=node('th'),button=node('button',key,'stat-pick');
        button.dataset.group=key;button.type='button';button.setAttribute('aria-pressed','false');
        button.onclick=()=>pick(key,rows,button);
        th.scope='row';th.append(button);row.append(th);
        row.insertCell().textContent=fmt(rows.length);
        row.insertCell().textContent=(100*rows.length/total).toFixed(1)+'%';
      }
      groupCounts.update(page,Math.ceil(groups.length/40));
    }
    selected.append(names.element);
    function showPeople(page) {
      entries.replaceChildren(...matched.slice(page * 20, page * 20 + 20).map(p => {
        const li = node('li');
        li.append(profile(p.i));
        return li;
      }));
      names.update(page, Math.ceil(matched.length / 20));
    }
    function showGroups(page) {
      groupPage = page;
      selected.hidden = true;
      body.querySelectorAll('button').forEach(button=>button.setAttribute('aria-pressed','false'));
      const max = groups.reduce((highest, [,rows]) => Math.max(highest, rows.length), 1);
      const total = groups.reduce((sum,[,rows]) => sum+rows.length,0);
      const bands = [];
      let running = 0;
      figure.hidden = !total;
      centre.textContent = fmt(total);
      bars.replaceChildren(...groups.slice(page*12, page*12+12).map(([key,rows],index) => {
        const start = running;
        running += rows.length;
        bands.push(inks[index]+' '+(100*start/total)+'% '+(100*running/total)+'%');
        const li = node('li'), b = node('button');
        const track = node('span', '', 'cohort-track'), fill = node('span');
        fill.style.width = (100 * rows.length / max) + '%';
        fill.style.background = inks[index];
        b.title = key + ' · ' + (100*rows.length/total).toFixed(1) + '%';
        track.append(fill);
        b.setAttribute('aria-pressed','false');
        b.append(node('span',key), track, node('strong',fmt(rows.length)));
        b.dataset.group=key;
        b.onclick=()=>pick(key,rows,b);
        li.append(b);
        return li;
      }));
      if (total) {
        const other = total-running;
        if (other) bands.push('#d8dece '+(100*running/total)+'% 100%');
        wheel.style.background = 'conic-gradient('+bands.join(',')+')';
        caption.textContent = other ? fmt(other)+' people in other groups, shown in grey.' :
          'Share of all represented people';
      }
      pages.update(groupPage, Math.ceil(groups.length/12));
    }
    host.classList.add('cohort-panel');
    host.append(node('p','Statistics explorer','eyebrow'), node('h2','First names, places and dates'),
      node('p','Select a bar to see the people behind it. Births include baptisms where birth information is missing. Deaths include burials.'),
      controls, summary, composition, pages.element, details, method, selected);
    listen(() => {
      const buckets = new Map();
      let total = 0, counted = 0;
      for (const p of people) {
        const inEra = !era.value || (+era.value ? p.year && p.year < +era.value : century(p) === era.value);
        if (!inEra || (sex.value && (p.sex || '-') !== sex.value) ||
            (surname.value && p.surname !== surname.value) || (region.value && p.birth !== region.value)) continue;
        total++;
        const key = metric.value === 'move' ? p.birth && p.death && (p.birth + ' → ' + p.death) :
          metric.value === 'period' ? century(p) : p[metric.value];
        if (!key) continue;
        counted++;
        if (!buckets.has(key)) buckets.set(key, []);
        buckets.get(key).push(p);
      }
      groups = [...buckets].sort(([a,x],[b,y]) => (!order.value && y.length-x.length) || a.localeCompare(b,undefined,{numeric:true}));
      summary.textContent = fmt(counted) + ' of ' + fmt(total) + ' selected people represented · ' + fmt(groups.length) + ' groups';
      showCounts(0);
      showGroups(0);
    });
  }
  const changeKinds = [
    ['major','Parent or rating level changed'],['fathers','New or replacement parents only'],
    ['levels','Rating level changes only'],['all','All changes, including percentages']
  ];
  function changeLabels(el, line) {
    const noun=line==='all' ? 'parent' : line;
    el.options[0].textContent=noun[0].toUpperCase()+noun.slice(1)+' or rating level changed';
    el.options[1].textContent='New or replacement '+noun+'s only';
  }

  // Search recorded comparisons across the entire history, independently of
  // the number of dates visible on the daily chart. Build rows on demand.
  function individualFindings(items, matching, initial) {
    const section=node('details',null,'progress-section'), title=node('summary');
    section.id='individual-findings';
    const label=node('h2','Individual findings');
    label.id='individual-findings-title';
    title.append(label,node('span','Search the published assessments by name, profile ID or date.','meta'));
    const filters=node('div',null,'reader-filters'), count=node('p',null,'reader-count');
    const kind=select([...changeKinds.slice(0,3),['research',changeKinds[3][1]],
      ['change','Confidence changes (percentages or grades)'],['first','First individual ratings'],['all','All assessments']]);
    kind.id='findings-kind'; kind.autocomplete='off';
    const search=node('input'), outside=node('input');
    search.type='search'; search.id='findings-search'; search.placeholder='Name, profile ID or date';
    outside.type='checkbox'; outside.id='findings-all-cohorts';
    filters.append(field('Show',kind),field('Search findings',search),field('Include people outside the selected cohort',outside));
    const wrap=node('div',null,'table-wrap'), table=node('table'), head=table.createTHead().insertRow();
    wrap.tabIndex=0;
    wrap.setAttribute('role','region'); wrap.setAttribute('aria-label','Individual parent assessments');
    for (const value of ['Review date','Child and parent','Individual assessment','Evidence and reason']) {
      const th=node('th',value); th.scope='col'; head.append(th);
    }
    const body=table.createTBody(), more=node('button','Show 100 more');
    body.id='findings-rows'; count.id='findings-count'; count.setAttribute('role','status');
    more.id='findings-more'; more.type='button'; more.hidden=true;
    wrap.append(table);
    section.append(title,node('p','Published parent assessments, newest first. Undated assessments appear last. '+
      'The line and confidence filters above apply across all dates. Percentages appear only when recorded.'),
      filters,count,wrap,more);
    let rows=[], limit=0, dirty=true;
    function appendRows() {
      for (const [item,row] of rows.slice(limit,limit+100)) {
        const tr=body.insertRow(), {child,parent,role,old,reading,note}=row;
        tr.insertCell().textContent=item.date || 'Date not recorded';
        const pair=tr.insertCell();
        pair.append(profile(child),node('br'),role[0].toUpperCase()+role.slice(1)+': ',profile(parent));
        if (old) pair.append(node('br'),'Replaces ',profile(old[1]));
        tr.insertCell().textContent=reading;
        const evidence=tr.insertCell();
        evidence.append(anchor(item.url,item.title));
        if (note) evidence.append(node('p',note,'meta'));
      }
      limit+=100;
      more.hidden=limit>=rows.length;
    }
    function render() {
      if (!section.open) {dirty=true;return;}
      if (!dirty) return;
      dirty=false;
      const query=fold(search.value.trim());
      rows=[];
      for (const item of items) {
        for (const row of matching(item,kind.value,outside.checked)) {
          if (query) {
            const names=[row.child,row.parent,row.old?.[1]].filter(i=>i!=null)
              .flatMap(i=>[people[i].name,people[i].id,people[i].external]);
            if (!fold([item.date,item.title,row.note,...names].join(' ')).includes(query)) continue;
          }
          rows.push([item,row]);
        }
      }
      count.textContent=fmt(rows.length)+(rows.length===1?' assessment':' assessments')+
        (outside.checked?' · all birth dates':' · selected birth dates');
      wrap.hidden=!rows.length;
      body.replaceChildren();limit=0;appendRows();
    }
    function sync(value) {
      kind.value=value==='all'?'research':value;
    }
    sync(initial);
    const saved=params.get('findingsKind');
    if (saved && [...kind.options].some(o=>o.value===saved)) kind.value=saved;
    search.value=params.get('findingsSearch')||'';
    outside.checked=params.get('allCohorts')==='1';
    section.open=!!(saved || search.value || outside.checked);
    section.ontoggle=render;
    more.onclick=appendRows;
    filters.oninput=()=>{
      saveQuery({findingsKind:kind.value,findingsSearch:search.value.trim(),allCohorts:outside.checked?'1':''});
      dirty=true;render();
    };
    return {section,reset() {
      search.value='';outside.checked=false;
    },refresh(line, value) {
      if (value) sync(value);
      changeLabels(kind,line);
      dirty=true;render();
    }};
  }

  function changeLog(target) {
    if (!data.findings.length && !data.undated?.length) return;
    const days = new Map();
    const allItems=[];
    for (const [date,title,url,changes,assessments=[],replacements=[],details={}] of [...data.findings,...(data.undated||[])]) {
      const item={date,title,url,changes,assessments,replacements,details};
      if (assessments.length) allItems.push(item);
      if (!date) continue;
      if (!days.has(date)) days.set(date,[]);
      days.get(date).push(item);
    }
    const legend = node('ul',null,'daily-key');
    const chart = node('div',null,'daily-chart'), detail = node('div',null,'daily-detail');
    detail.setAttribute('aria-live','polite');
    const navigation = node('div',null,'daily-pager');
    const older = node('button','Earlier dates'), newer = node('button','Later dates');
    navigation.append(older,newer);
    const labels = ['New links','Ratings raised','Ratings lowered','Findings','Replacements'];
    const grades = ['Disproved','Unassessed','Possible','Probable','Documented'];
    const table = node('table'), tableWrap = node('div',null,'table-wrap');
    tableWrap.append(table);
    table.createCaption().textContent='Changes in the chart by date';
    const dailyRows=table.createTBody();
    let range, offset, scope, line, minimum;
    const pageSize = 30;
    const changeKind=select(changeKinds);
    changeKind.id='progress-changes'; changeKind.autocomplete='off';
    if (changeKinds.some(([key])=>key===params.get('changes'))) changeKind.value=params.get('changes');
    const chartKind=()=>changeKind.value==='all'?'research':changeKind.value;
    const individual=allItems.length ? individualFindings(allItems,matching,changeKind.value) : null;
    function matching(item, kind=chartKind(), outside=false) {
      if (!item.assessments.length) return [];
      const eligible = i => {
        const [child,parent,role,from,to]=item.assessments[i];
        return (outside || (scope.has(child) && scope.has(parent))) && (line==='all'||role===line) &&
          (to>=minimum || (from!=null && from>=minimum));
      };
      // Only join the two sides when both were published and in scope.
      const replaced=new Map(), withdrawn=new Set();
      for (const [old,next] of item.replacements) if (eligible(old) && eligible(next)) {
        replaced.set(next,item.assessments[old]); withdrawn.add(old);
      }
      const rows=[];
      item.assessments.forEach(([child,parent,role,from,to],i)=>{
        if (withdrawn.has(i) || !eligible(i)) return;
        const meta=item.details[i] || {}, old=replaced.get(i);
        const start=meta.before_estimate, end=meta.after_estimate;
        const first=from==null, level=!first && from!==to;
        const percent=!first && start!=null && end!=null && start!==end;
        if (kind==='major' && !first && !level) return;
        if (kind==='fathers' && !first) return;
        if (kind==='levels' && !level) return;
        if (kind==='research' && !first && !level && !percent) return;
        if (kind==='change' && !level && !percent) return;
        if (kind==='first' && (!first || old)) return;
        const grade=(label,n)=>label+(n==null?'':' ('+n+'%)');
        const before=first?'New link':grade(meta.before || grades[from+1],start);
        const reading=before+' → '+grade(meta.after || grades[to+1],end);
        rows.push({child,parent,role,old,reading,note:meta.note,
          series:old?4:first?0:level?(to>from?1:2):percent?(end>start?1:2):null});
      });
      return rows;
    }
    function summarize(items) {
      const counts = [0,0,0,items.length,0];
      for (const item of items) for (const {series} of matching(item)) {
        if (series!=null) counts[series]++;
      }
      return counts;
    }
    function dayDetail(items) {
      const ul=node('ul',null,'daily-findings');
      for (const item of items) {
        const li=node('li');
        li.append(anchor(item.url,item.title));
        for (const {child,parent,role,reading,old} of matching(item)) {
          const change=node('p',null,'daily-change');
          change.append(profile(child),' · '+role+' · ');
          if (old) change.append(profile(old[1]),' ('+grades[old[3]+1]+', withdrawn) → ');
          change.append(profile(parent),' · '+reading);
          li.append(change);
        }
        ul.append(li);
      }
      detail.append(ul);
    }
    const label = (date, counts) => [date, ...counts.map((n,i)=>labels[i]+' '+fmt(n))].join(' · ');
    let selectedDate=params.get('day') || '';
    function plot() {
      if (!scope) return;
      const rows = range ? Array.from({length:range},(_,i) => {
        const date = new Date(Date.parse(newest)-86400000*i).toISOString().slice(0,10);
        return [date,shownDays.get(date) || []];
      }) : dates.slice(offset,offset+pageSize);
      navigation.hidden = range !== 0 || dates.length <= pageSize;
      older.disabled = offset+pageSize >= dates.length;
      newer.disabled = offset === 0;
      const series = rows.reverse().map(([date,items]) => ({date,items,counts:summarize(items)}));
      const totals = series.reduce((sum,row) => row.counts.map((n,i) => sum[i]+n),[0,0,0,0,0]);
      const ratings = totals[0]+totals[1]+totals[2]+totals[4] > 0;
      const seriesKeys = ratings ? [0,1,4,2] : [3];
      const top = Math.max(1,...series.map(({counts:c})=>ratings ? c[0]+c[1]+c[4] : c[3]));
      const bottom = Math.max(...series.map(({counts:c})=>c[2]));
      legend.replaceChildren();
      detail.replaceChildren();
      chart.replaceChildren();
      table.tHead?.remove();
      const header=table.createTHead().insertRow();
      for (const name of ['Date',...seriesKeys.map(i=>labels[i])]) {
        const th=node('th',name);th.scope='col';header.append(th);
      }
      dailyRows.replaceChildren();
      for (const i of seriesKeys) {
        const item = node('li',null,'daily-series-'+i);
        item.append(labels[i]+' ',node('strong',fmt(totals[i])));
        legend.append(item);
      }
      const axis = node('div',null,'daily-axis');
      axis.setAttribute('aria-hidden','true');
      axis.append(node('span',fmt(top)),node('span','0'));
      if (bottom) axis.append(node('span','−'+fmt(bottom)));
      chart.append(axis);
      const columns = node('div',null,'daily-columns');
      chart.classList.toggle('has-loss',Boolean(bottom));
      columns.classList.toggle('dense',series.length > 17);
      chart.append(columns);
      let selected;
      const segment = (n,i,limit) => {
        const bar = node('span',null,'daily-series-'+i);
        bar.style.height = (n/limit*100)+'%';
        return bar;
      };
      for (const {date,items,counts} of series) {
        const b = node('button');
        b.title = label(date,counts);
        b.setAttribute('aria-label',b.title);
        b.disabled = !items.length;
        const up = node('span',null,'daily-gain');
        if (ratings) up.append(...[0,1,4].map(i=>segment(counts[i],i,top)));
        else up.append(segment(counts[3],3,top));
        b.append(up);
        if (bottom) {
          const down = node('span',null,'daily-loss');
          down.append(segment(counts[2],2,bottom));
          b.append(down);
        }
        const short = date.length===10 ? new Date(date).toLocaleDateString('en-GB',
          {day:'numeric',month:'short',timeZone:'UTC'}) : date;
        b.append(node('span',short,'daily-date'));
        b.setAttribute('aria-pressed','false');
        const choose = save => {
          selected?.setAttribute('aria-pressed','false');
          detail.replaceChildren();
          selected = selected===b ? null : b;
          selectedDate=selected?date:'';
          if (save) saveQuery({day:selectedDate});
          if (!selected) return;
          b.setAttribute('aria-pressed','true');
          detail.append(node('strong',b.title));
          dayDetail(items);
        };
        b.onclick=()=>choose(true);
        if (items.length && date===selectedDate) choose(false);
        if (items.length) {
          const row=dailyRows.insertRow(), cell=node('th'), button=node('button',date);
          cell.scope='row'; button.type='button';
          button.onclick=()=>{
            if (selected!==b) b.click();
            detail.focus();
          };
          cell.append(button);row.append(cell);
          for (const key of seriesKeys) row.insertCell().textContent=fmt(counts[key]);
        }
        columns.append(b);
      }
      columns.scrollLeft = columns.scrollWidth;
      explanation.textContent = (ratings
        ? 'Bars above zero show new links, stronger ratings and replacements. Lower ratings appear below zero. '
        : 'No parent ratings changed in this selection. Bars count all dated findings. ') +
        'Select a day to see its findings.';
    }
    function movePage(delta) {
      offset+=delta;
      selectedDate='';
      saveQuery({day:''});
      plot();
    }
    older.onclick = () => movePage(pageSize);
    newer.onclick = () => movePage(-pageSize);
    const explanation = node('p',null,'meta');
    const tools = node('div', '', 'reader-filters daily-range'), list = node('ol', '', 'cohort-log');
    const buttons = [], newest = [...days.keys()].find(d => /^\d{4}-\d\d-\d\d$/.test(d));
    const count = node('p', '', 'reader-count');
    count.setAttribute('role','status');
    const more = node('button', 'Show 20 more dates');
    let dates = [], n = 0, shownDays = new Map();
    function show() {
      for (const [date,items] of dates.slice(n,n+20)) {
        const li = node('li'), details = node('details');
        const changes = items.reduce((a,b) => a+(specific()?matching(b).length:b.changes), 0);
        details.append(node('summary', `${date} · ${items.length} finding${items.length===1?'':'s'} · ${changes} assessment change${changes===1?'':'s'}`));
        for (const item of items) details.append(anchor(item.url, item.title));
        li.append(details); list.append(li);
      }
      n += 20;
      more.hidden = dates.length <= n;
    }
    more.onclick = show;
    const specific=()=>['fathers','levels'].includes(changeKind.value);
    function included(item) {
      if (specific()) return matching(item).length>0;
      // Keep the general findings diary, including dates without a parent
      // assessment. A percentage-only change belongs to the wider view.
      return changeKind.value==='all' || !item.assessments.length ||
        item.assessments.some(([, , ,from,to])=>from!==to);
    }
    function filter(d, save = false) {
      if (save) saveQuery({days:d || 'all',range:''});
      list.replaceChildren(); n = 0;
      buttons.forEach(([limit,button]) => button.setAttribute('aria-pressed', String(limit===d)));
      dates = [];
      for (const [date,items] of days) {
        if (d && (date.length!==10 || Date.parse(newest)-Date.parse(date)>=d*86400000)) continue;
        const shown=items.filter(included);
        if (shown.length) dates.push([date,shown]);
      }
      shownDays=new Map(dates);
      range = d;
      if (!shownDays.has(selectedDate)) {
        if (selectedDate) saveQuery({day:''});
        selectedDate='';
      }
      offset=!range && selectedDate ? Math.floor(dates.findIndex(([date])=>date===selectedDate)/pageSize)*pageSize : 0;
      const total = dates.reduce((sum, [,items]) => sum + items.length, 0);
      count.textContent = fmt(total) + (total === 1 ? ' dated finding' : ' dated findings') +
        (d ? ' · '+new Date(Date.parse(newest)-(d-1)*86400000).toISOString().slice(0,10)+' to '+newest : ' · all recorded dates');
      show();
      plot();
    }
    for (const d of newest ? [14,30,0] : [0]) {
      const b = node('button', d ? d + ' days' : 'All dates');
      b.onclick = () => filter(d, true);
      tools.append(b); buttons.push([d,b]);
    }
    const windowSize=params.get('days') || params.get('range');
    const initialRange=newest?30:0;
    const olderBookmark=days.has(selectedDate) && (selectedDate.length!==10 ||
      Date.parse(newest)-Date.parse(selectedDate)>=30*86400000);
    range=!newest || windowSize==='all' || (!windowSize && olderBookmark) ? 0 : windowSize==='14' ? 14 : initialRange;
    const daily = node('details',null,'progress-section');
    daily.id = 'progress-history'; daily.open = true;
    const entries = node('details',null,'daily-entries');
    detail.tabIndex=-1;
    const breakdown=node('details',null,'daily-entries');
    breakdown.id='research-history-table';
    breakdown.append(node('summary','Changes per day'),tableWrap,
      node('p','A replacement counts once when the same finding rules out one birth parent and records another in the same role. Both links must meet the filters.','meta'));
    entries.append(node('summary','Findings by date'),list,more);
    const bar = node('div',null,'daily-explanation');
    bar.append(explanation,tools);
    const title=node('summary');
    const heading=node('h2','What changed each day');
    heading.id='history-title'; title.append(heading);
    daily.append(title);
    const description=node('p',null,'meta');
    description.id='research-history-scope';
    if (individual) {
      const filters=node('div',null,'reader-filters');
      filters.append(field('Show daily changes',changeKind),anchor('#individual-findings','Search across dates'));
      daily.append(filters,description);
    }
    tools.setAttribute('role','group');
    tools.setAttribute('aria-label','Date range');
    daily.append(count,legend,bar,chart,navigation,detail,breakdown,entries);
    if (days.size) target.append(daily);
    if (individual) target.append(individual.section);
    changeKind.onchange=()=>{
      saveQuery({changes:changeKind.value,findingsKind:''});
      filter(range);
      individual.refresh(line,changeKind.value);
    };
    controls.addEventListener('reset',()=>{
      changeKind.value='major';
      selectedDate='';
      saveQuery({changes:'',range:'',days:'',day:'',findingsKind:'',findingsSearch:'',allCohorts:'',through:'',links:''});
      individual?.reset();
      individual?.refresh(line,changeKind.value);
      filter(initialRange);
    });
    return (ids,role,limit,cutoff) => {
      if (ids === scope && role === line && limit === minimum) return;
      if (scope && selectedDate) {
        selectedDate='';
        saveQuery({day:''});
      }
      scope = ids; line = role; minimum = limit;
      changeLabels(changeKind,line);
      description.textContent='Parent changes for '+(cutoff?'people born through '+cutoff:'all birth dates')+
        '. Both people must be in the selection. Undated assessments appear only in the individual findings.';
      filter(range);
      individual?.refresh(line);
    };
  }


  function progress(target, updateLog) {
    const years = people.map(p => p.year).filter(Boolean);
    const cutoffs = [];
    if (years.length) {
      const lo = years.reduce((a,b)=>Math.min(a,b)), hi = years.reduce((a,b)=>Math.max(a,b));
      for (let through = Math.ceil(lo/50)*50; through < hi + 50; through+=50) cutoffs.push([through, 'Born through '+through]);
    }
    const compact = host.dataset.cohorts === 'findings';
    if (!params.has('cutoff') && params.has('through')) params.set('cutoff',params.get('through'));
    if (!params.has('confidence') && params.has('links')) params.set('view',params.get('links'));
    if (!params.has('confidence') && params.has('view')) {
      params.set('confidence', {working:'0', supported:'2', confident:'3'}[params.get('view')] || '0');
    }
    const era = input('cutoff','Birth dates',[['','All dates'], ...cutoffs]);
    const role = input('parent','Line',[['all','All parents'],['father','Fathers'],['mother','Mothers']]);
    if (compact && !params.has('parent') && data.links.some(e => e[2] === 'father')) role.value = 'father';
    if (compact && !params.has('cutoff') && cutoffs.some(([n]) => n === 1850)) era.value = '1850';
    const threshold = input('confidence','Count links',[['0','All working links'],['2','Probable or stronger'],['3','Documented only']]);
    const indicators = node('dl', null, 'cohort-metrics');
    const filters = node('div', '', 'reader-filters');
    if (!params.has('rank') && params.has('priority-order'))
      params.set('rank', {branch:'',working:'working',confident:'pairs'}[params.get('priority-order')] || '');
    if (!params.has('priority') && params.has('priority-kind'))
      params.set('priority', {unknown:'absent',named:'uncertain'}[params.get('priority-kind')] || '');
    const focus = input('priority','Priorities',[['','Missing and uncertain'],['absent','No recorded parent'],['uncertain','Named below documented'],['heads','Unattached family heads']]);
    const order = input('rank','Rank priorities by',[['','Largest descendant branch'],['pairs','Potential gain in documented pairs'],['working','Working pairs depending on link'],['early','Earliest dated people'],['alpha','Name']]);
    const search = input('personQuery','Name or profile ID');
    const early = input('early','Early connections',[['','All eligible dates'],['1','Children dated by 1650']]);
    const priorities = priorityTable('Missing and uncertain parent links');
    const notes = node('p','Counts use the selected birth dates. A cutoff excludes undated people and links to people outside that group. Father and mother filters use the role on a link or the recorded sex of the parent. Links of unspecified role appear under All parents. Disproved links are excluded.','note');
    const method = node('details');
    method.append(node('summary','How the priorities are calculated'),notes,
      node('p','The threshold affects the group totals. Priorities always inspect the working links. The branch includes the child and counts each descendant once. Working pairs depend on a link when removing it would disconnect those people. An alternative path keeps them connected. For a named candidate, the potential gain counts the pairs of people who would become connected if this one link were documented. A large number is a research priority, never proof. Where several parents are recorded, each candidate is listed separately.'));
    const result = node('p', '', 'reader-count');
    result.setAttribute('role','status');
    const more = node('button','Show 20 more');
    more.type = 'button';
    let rows = [], offset = 0, groups;
    const thresholds = [[0,'Working links'],[2,'Probable or stronger'],[3,'Documented only']];
    const compare = node('details', null, 'cohort-baseline');
    compare.id = 'cohort-tracking';
    const tables = node('div');
    const download = node('button','Export comparison');
    download.type = 'button';
    compare.append(node('summary','Compare thresholds and birth dates'),
      node('p','The first table holds the people fixed while the evidence threshold changes. The second keeps the threshold fixed as later births enter the group. These are different views of the current research.'),
      tables,download);
    const publication = node('p', null, 'meta');
    publication.append(anchor('progress.html#parent-links','Published coverage'));
    if (data.findings.length) publication.append(' · ',anchor('progress.html#history','Available snapshots'));
    const totals = (group, members, result) => ({
      group, people:members.length, withParent:result.covered, joined:result.joined,
      largestGroup:result.largest, connectedPairs:result.pairs
    });
    function table(caption, rows, selected, pick) {
      const box = node('div',null,'table-wrap');
      const table = node('table');
      table.append(node('caption', caption));
      const head = table.createTHead().insertRow();
      for (const label of ['Group','People','With a parent','Joined','Largest group','Connected pairs']) {
        const th = node('th',label);
        th.scope = 'col'; head.append(th);
      }
      const body = table.createTBody();
      for (const [i,row] of rows.entries()) {
        const tr = body.insertRow();
        const cell = node('th');
        cell.scope = 'row';
        const choose = node('button',row.group);
        choose.type = 'button';
        choose.setAttribute('aria-pressed',String(selected===i));
        choose.onclick = () => pick(i);
        cell.append(choose); tr.append(cell);
        for (const n of Object.values(row).slice(1)) tr.insertCell().textContent = fmt(n);
      }
      box.append(table);
      return box;
    }
    const byBirth = [['','All dates'], ...cutoffs];
    let lastComparison = '';
    function compareGroups() {
      if (!compare.open || !groups) return;
      const key = groups.key + '/' + threshold.value;
      if (key === lastComparison) return;
      lastComparison = key;
      const {members,links,networks} = groups;
      const levels = thresholds.map(([score,label]) => {
        if (!networks.has(score)) networks.set(score, network(members, links, score));
        return totals(label, members, networks.get(score));
      });
      const eligible = data.links.filter(([, ,r]) => role.value==='all' || role.value===r);
      const dates = byBirth.map(([cutoff,label]) => {
        const group = cutoff ? people.filter(p => p.year && p.year<=cutoff) : people;
        const ids = new Set(group.map(p => p.i));
        const edges = eligible.filter(([c,p]) => ids.has(c) && ids.has(p));
        return totals(label, group, network(group, edges, +threshold.value));
      });
      const pick = (field, index) => {
        field.selectedIndex = index;
        field.dispatchEvent(new Event('input',{bubbles:true}));
        field.focus();
      };
      tables.replaceChildren(table('Same people at each threshold',levels,threshold.selectedIndex, i=>pick(threshold,i)));
      if (dates.length > 1) tables.append(table('Same threshold at each cutoff',dates,era.selectedIndex, i=>pick(era,i)));
      const settings = {parent:role.value, cutoff:era.value || null, confidence:threshold.selectedOptions[0].textContent};
      download.onclick = () => window.GenealogyReader.download('connection-coverage.json',
        JSON.stringify({settings,levels,dates},null,2)+'\n');
    }
    compare.ontoggle = compareGroups;
    const shortcuts = node('div',null,'cohort-shortcuts');
    for (const [title,kind,rank] of [['Missing fathers','absent',''],['Earliest uncertain links','uncertain','early'],
                                     ['Unattached family heads','heads','early']]) {
      const b = node('button',title);
      b.type = 'button';
      b.onclick = () => {
        role.value = kind==='absent' ? 'father' : 'all';
        focus.value = kind;
        order.value = rank;
        search.value = '';
        early.value = '';
        controls.dispatchEvent(new Event('input'));
        question.open = true;
        focus.focus();
      };
      shortcuts.append(b);
    }

    function priorityTable(label, heads=false) {
      const wrap = node('div',null,'table-wrap cohort-priorities');
      const table = node('table'), top = table.createTHead().insertRow();
      table.setAttribute('aria-label',label);
      const names = heads ? ['Family head','First birth cutoff','Children','Descendants'] :
        ['Parent → child','Current assessment','Child and descendants','Working pairs depending on link',
         'Documented pairs gained','Next evidence check'];
      for (const name of names) {
        const cell = node('th',name);
        cell.scope = 'col';
        top.append(cell);
      }
      const body = table.createTBody();
      wrap.append(table);
      function append(rows) {
        for (const {i,parent,label,n,gain,working,children} of rows) {
          const row = body.insertRow();
          const title = node('th');
          title.scope = 'row';
          row.append(title);
          const cell = value => {
            const td = row.insertCell();
            td.dataset.label = names[td.cellIndex];
            td.append(value);
          };
          if (parent!=null) title.append(profile(parent),' → ');
          title.append(profile(i));
          if (heads) {
            const born = people[i].year;
            cell(born ? String(Math.ceil(born/50)*50) : 'Undated');
            cell(fmt(children));
            cell(fmt(n));
          } else {
            cell(label);
            cell(fmt(n+1));
            cell(working==null ? 'Unknown' : fmt(working));
            cell(gain==null ? 'Unknown' : fmt(gain));
            if (parent==null) cell(anchor('records.html?person='+encodeURIComponent(people[i].id),'Check records'));
            else {
              const query = new URLSearchParams({a:people[i].id,b:people[parent].id});
              cell(anchor('compare.html?'+query,'Compare evidence'));
            }
          }
        }
        wrap.hidden = !body.rows.length;
      }
      return {wrap, append, clear:()=>body.replaceChildren()};
    }
    function append() {
      priorities.append(rows.slice(offset,offset+20));
      offset += 20;
      more.hidden = offset>=rows.length;
    }
    more.onclick = append;

    // These lists have independent filters but use the same links and dates.
    function additional(id, title, heads) {
      const section = node('details',null,'progress-section');
      section.id = id;
      const bar = node('div', null, 'reader-filters');
      const query = node('input'); query.type = 'search'; query.name = heads ? 'headSearch' : 'joinSearch';
      query.value = params.get(query.name) || '';
      const before = node('input'); before.type = 'checkbox';
      before.name = heads ? 'earlyHeads' : 'earlyJoins';
      before.checked = params.get(before.name) === '1';
      const label = field('Dated by 1650', before);
      label.prepend(before);
      bar.append(field(heads ? 'Find a family' : 'Find an early connection',query), label);
      const matches = node('p',null,'reader-count'); matches.setAttribute('role','status');
      const list = priorityTable(title,heads);
      const next = node('button',heads ? 'More family heads' : 'More early connections');
      section.append(node('summary',title),bar,matches,list.wrap,next);
      let found = [], shown = 0;
      function batch() {
        list.append(found.slice(shown,shown+20));
        shown += 20;
        next.hidden = shown >= found.length;
      }
      function update() {
        if (!section.open || !groups) return;
        const term = fold(query.value.trim());
        found = groups.candidates.filter(({i,parent,n}) => {
          const p = people[i], other = people[parent];
          return (heads ? parent == null && n : parent != null && p.year) &&
            (!before.checked || (p.year && p.year<=1650)) &&
            fold([p.id,p.name,p.external,other?.name,other?.id,other?.external].join(' ')).includes(term);
        });
        found.sort((a,b) => (heads ? b.n-a.n : people[a.i].year-people[b.i].year)
          || people[a.i].name.localeCompare(people[b.i].name));
        shown = 0; list.clear();
        matches.textContent = fmt(found.length) + (heads ? ' unattached heads with descendants' : ' dated links below documented');
        batch();
      }
      next.onclick = batch;
      bar.oninput = () => {
        saveQuery({[query.name]:query.value, [before.name]:before.checked ? '1' : ''});
        update();
      };
      section.ontoggle = update;
      section.open = Boolean(query.value || before.checked);
      return {section, update};
    }
    const earliest = additional('early-connections','Earliest connections to investigate',false);
    const heads = additional(compact ? 'family-heads' : 'priority-heads','Unattached family heads',true);
    function draw() {
      const key = [era.value,role.value].join('/');
      if (!groups || groups.key !== key) {
        const members = people.filter(p => !era.value || (p.year && p.year<=+era.value));
        const ids = new Set(members.map(p=>p.i));
        const links = data.links.filter(([c,p,r]) => ids.has(c) && ids.has(p) && (role.value==='all'||role.value===r));
        const descendantsOf = descendants(links), firm = network(members,links,3);
        const byChild = new Map(), children = new Map(), pairs = dependentPairs(links);
        links.forEach(([child,parent],index)=>{
          if (!byChild.has(child)) byChild.set(child,[]);
          byChild.get(child).push(index);
          if (!children.has(parent)) children.set(parent,new Set());
          children.get(parent).add(child);
        });
        const candidates = [];
        const missing = {all:'No recorded parent',father:'No recorded father',mother:'No recorded mother'}[role.value];
        for (const p of members) {
          const parents = byChild.get(p.i) || [];
          if (!parents.length) candidates.push({i:p.i, label:missing, n:descendantsOf(p.i), children:children.get(p.i)?.size||0});
          for (const index of parents) {
            const [,parent,,score,label] = links[index];
            if (score<3) candidates.push({i:p.i, parent, label, n:descendantsOf(p.i), working:pairs[index], gain:firm.gain(p.i,parent)});
          }
        }
        groups = {key, ids, members, links, candidates, networks:new Map([[3,firm]])};
      }
      const {members,links,candidates,networks} = groups;
      const t = +threshold.value;
      updateLog?.(groups.ids,role.value,t,era.value);
      if (!networks.has(t)) networks.set(t,network(members,links,t));
      const stats = networks.get(t);
      summary.textContent = fmt(members.length)+' of '+fmt(people.length)+' people in this group';
      indicators.replaceChildren(...[['With a parent link',stats.covered],['Joined to relatives',stats.joined],['Largest group',stats.largest],
        ['Groups including singletons',stats.components],['Connected pairs',stats.pairs]].map(([title,n]) => {
        const item = node('div');
        item.append(node('dt',title),node('dd',fmt(n)));
        return item;
      }));
      const term = fold(search.value.trim());
      const matches = i => i != null && fold([people[i].name, people[i].id, people[i].external].join(' ')).includes(term);
      rows = candidates.filter(r => (!early.value || (people[r.i].year && people[r.i].year <= 1650)) &&
        (!term || matches(r.i) || matches(r.parent)) &&
        (!focus.value || (focus.value==='heads' ? r.parent==null && r.n : focus.value==='absent' ? r.parent==null : r.parent!=null)));
      rows.sort((a,b) => {
        const diff = order.value==='working' ? (b.working??-1)-(a.working??-1) :
          order.value==='pairs' ? (b.gain??-1)-(a.gain??-1) :
          order.value==='early' ? (people[a.i].year||Infinity)-(people[b.i].year||Infinity) :
          order.value==='alpha' ? 0 : b.n-a.n;
        return diff || (['pairs','working'].includes(order.value) && b.n-a.n) || people[a.i].name.localeCompare(people[b.i].name);
      });
      result.textContent = rows.length ? fmt(rows.length)+' lines to investigate' : 'No priorities match these filters.';
      priorities.clear();
      offset = 0;
      append();
      compareGroups();
      refreshHistory();
      earliest.update(); heads.update();
    }
    const section = (id, title, open, ...children) => {
      const details = node('details',null,'progress-section');
      details.id = id; details.open = open;
      details.append(node('summary',title),...children);
      return details;
    };
    const heading = section('key-measures','Key measures',true,summary,indicators);
    const intro = node('div',null,'progress-intro');
    if (data.findings.length) intro.append(node('p','Latest finding · '+data.findings[0][0],'eyebrow'));
    intro.append(node('p','See how much of the family is connected and what changed with each finding.'));
    const links = node('p');
    links.append(anchor('tree.html','Explore the whole tree →'),anchor('#early-connections','Early connections'));
    if (compact && document.getElementById('lf-feed')) links.append(anchor('#lf-feed','Latest findings below ↓'));
    intro.append(links);
    if (target.querySelector('#progress-history')) controls.append(anchor('#progress-history','Daily changes'));
    if (target.querySelector('#individual-findings') && !target.querySelector('#progress-history'))
      controls.append(anchor('#individual-findings','Individual findings'));
    controls.append(anchor('#explore','Explore'),anchor('#method','Method'));
    const daily = target.querySelector('#progress-history,#individual-findings');
    if (daily) daily.before(intro,controls);
    else target.append(intro,controls);
    const question = section('uncertain-connections','Which missing or uncertain links would help most?',
      ['priority','rank','early','personQuery'].some(k => params.has(k)),filters,result,priorities.wrap,more);
    const explore = section('explore','Explore further',true,shortcuts,publication);
    method.id = 'method';
    target.append(heading, explore, question, earliest.section, heads.section, compare, method);
    const refreshHistory = window.GenealogyHistory(target, era, role);
    for (const el of [focus, order, early, search]) filters.append(el.parentElement);
    filters.oninput = () => controls.dispatchEvent(new Event('input'));
    listen(draw);
  }
  if (host.dataset.cohorts === 'statistics') {
    statistics();
  } else {
    const compact = host.dataset.cohorts === 'findings';
    const target = node(compact ? 'details' : 'section', null, 'cohort-panel');
    const heading=node('h2',compact?'Research progress':'Explore research progress');
    if (compact) {
      const disclosure=node('summary');disclosure.append(heading);target.append(disclosure);
    } else target.append(heading);
    host.append(target);
    progress(target, changeLog(target));
    target.append(anchor(compact ? 'progress.html' : 'findings.html', compact ? 'See all progress measures →' : 'Open the full findings log →'));
    if (compact) target.open = true;
    const follow = () => {
      const section = location.hash.slice(1);
      const alias = {connectivity:'key-measures', 'history-title':'progress-history','findings-title':'individual-findings',
                     'individual-findings-title':'individual-findings',
                     'early-connections-title':'early-connections','family-heads-title':'family-heads',
                     'cohorts-title':'cohort-tracking'};
      const id = Object.hasOwn(alias,section) ? alias[section] : section;
      const linked = ['research-progress','cohort-tracking','key-measures','progress-history','catalogue-history',
                      'uncertain-connections','early-connections','priority-heads','family-heads','research-history-table',
                      'individual-findings','method','explore'].includes(id);
      const configured = ['cutoff','rank','confidence','priority','parent','personQuery','days','early','changes','range','day','findingsSearch','findingsKind'].some(k => params.has(k));
      if (!linked && !configured) return;
      if (!compact && id === 'family-heads') return;
      if (compact) target.open = true;
      if (id === 'research-history-table') {
        const daily = document.getElementById('progress-history');
        if (daily) daily.open = true;
      }
      if (linked) {
        const destination = document.getElementById(id);
        if (destination?.tagName === 'DETAILS') destination.open = true;
        destination?.scrollIntoView({block:'start'});
      }
    };
    follow();
    window.addEventListener('hashchange',follow);
  }
})();

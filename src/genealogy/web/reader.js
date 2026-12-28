/* Shared offline reader controls. Generated links are relative to the project root. */
(() => {
  'use strict';
  const nav = window.GENEALOGY_NAVIGATION || [];
  const page = JSON.parse(document.getElementById('site-data').textContent);
  const root = page.site?.root || '';
  const base = new URL(root || './', location.href);
  const current = location.pathname.slice(base.pathname.length) || 'index.html';
  const view = document.body.dataset.view;
  const edition = new URLSearchParams(location.search).get('edition');
  if ((view === 'people' && edition === 'directory') ||
      (document.body.hasAttribute('data-portable') && edition === 'research')) {
    document.body.dataset.edition = edition;
  }
  const node = (tag, value, cls) => {
    const el = document.createElement(tag);
    if (value != null) el.textContent = value;
    if (cls) el.className = cls;
    return el;
  };
  const anchor = (url, title, cls) => {
    const a = node('a', title, cls);
    a.setAttribute('href', url);
    return a;
  };
  const fold = value => String(value ?? '').normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase();
  const storage = {
    key: key => 'genealogy-workbench-' + key + ':' + base.href,
    get(key, fallback) {
      try { return JSON.parse(localStorage.getItem(this.key(key))) ?? fallback; }
      catch (_) { return fallback; }
    },
    set(key, value) {
      try {localStorage.setItem(this.key(key), JSON.stringify(value)); return true;}
      catch (_) {return false;}
    }
  };
  function saveQuery(values, clearFragment=false) {
    const url = new URL(location.href);
    if (clearFragment) url.hash='';
    for (const [key, value] of Object.entries(values)) {
      if (value === undefined || value === null || value === '') url.searchParams.delete(key);
      else url.searchParams.set(key, value);
    }
    // Some browsers restrict history updates for local files.
    try {if (url.href !== location.href) history.replaceState(history.state, '', url.href);}
    catch (_) { /* Controls work even when an address cannot be saved. */ }
  }
  function download(filename, text, type = 'application/json') {
    const url = URL.createObjectURL(new Blob([text], {type}));
    const a = anchor(url, filename);
    a.download = filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  function select(options) {
    const el = node('select');
    for (const [value, label] of options) el.add(new Option(label, value));
    return el;
  }
  function field(label, input) {
    const el = node('label', label);
    el.append(input);
    return el;
  }
  function pager(label, move) {
    const element = node('nav', null, 'reader-pager');
    element.setAttribute('aria-label', label);
    const prev = node('button', '← Previous'), next = node('button', 'Next →'), display = node('span');
    prev.type = next.type = 'button';
    element.append(prev, display, next);
    let page = 0;
    prev.onclick = () => move(page - 1);
    next.onclick = () => move(page + 1);
    return {element, update(index, pages) {
      page = index;
      element.hidden = pages < 2;
      prev.disabled = page <= 0;
      next.disabled = page >= pages - 1;
      display.textContent = `Page ${page + 1} of ${pages}`;
    }};
  }
  // The notebook and offline search reuse an in-flight script. A failed
  // request is removed so the next attempt can recover a missing file.
  const requests = new Map();
  function loadScript(name, property, valid = Array.isArray, timeout = 0) {
    if (valid(window[property])) return Promise.resolve(window[property]);
    if (!requests.has(name)) requests.set(name, new Promise((resolve, reject) => {
      const script = node('script');
      let timer;
      const finish = () => {
        clearTimeout(timer);
        script.onload = script.onerror = null;
      };
      const fail = () => {
        finish();
        script.remove();
        requests.delete(name);
        reject(new Error('Unable to load ' + name));
      };
      script.src = root + name + '.js';
      script.onload = () => {
        if (!valid(window[property])) return fail();
        finish();
        resolve(window[property]);
      };
      script.onerror = fail;
      if (timeout) timer = setTimeout(fail,timeout);
      document.head.append(script);
    }));
    return requests.get(name);
  }
  async function readIndex(records = true, partial = false) {
    const [primary, extra] = await Promise.allSettled([
      loadScript('data/search-index', 'GENEALOGY_SEARCH_INDEX'),
      records ? loadScript('data/search-records', 'GENEALOGY_SEARCH_RECORDS') : []
    ]);
    const missing = primary.status !== 'fulfilled' || extra.status !== 'fulfilled';
    if (missing && !partial) throw new Error('Search index is incomplete');
    const rows = [...(primary.value || []), ...nav, ...(extra.value || [])];
    rows.partial = missing;
    return rows;
  }
  function searchClient(show, failure) {
    let worker, timer, ready, latest, serial = 0;
    let background = window.GENEALOGY_SEARCH_SIZE > 1500 &&
      /^https?:$/.test(location.protocol) && typeof Worker === 'function';
    function stop() {
      clearTimeout(timer);
      worker?.terminate();
      worker = null;
    }
    async function local(request) {
      try {
        ready ??= Promise.all([
          loadScript('assets/search', 'GenealogySearch', fn => typeof fn === 'function'),
          readIndex(true, true)
        ]).then(([prepare, rows]) => ({run:prepare(rows), partial:rows.partial}));
        const {run, partial} = await ready;
        if (request.id !== serial) return;
        if (partial) ready = null;
        show({...run(request), partial});
      } catch (_) {
        ready = null;
        if (request.id === serial) failure();
      }
    }
    function fallback() {
      stop();
      background = false;
      if (latest?.id === serial) local(latest);
    }
    function query(values) {
      latest = {...values, id:++serial};
      if (!background) return local(latest);
      try {
        if (!worker) {
          worker = new Worker(root + 'assets/search.js');
          worker.onmessage = ({data}) => {
            if (data.id !== serial) return;
            clearTimeout(timer);
            timer = setTimeout(stop, 30000);
            show(data);
          };
          worker.onerror = event => {event.preventDefault(); fallback();};
          worker.onmessageerror = fallback;
        }
        clearTimeout(timer);
        timer = setTimeout(fallback, 10000);
        worker.postMessage(latest);
      } catch (_) {fallback();}
    }
    function cancel() {
      ++serial;
      latest = null;
      if (worker) {
        clearTimeout(timer);
        timer = setTimeout(stop, 15000);
      }
    }
    window.addEventListener('pagehide', () => {cancel(); stop();});
    return {query, cancel};
  }

  const SIBLING_KINDS=['sibling','brother','sister','half_sibling','half-sibling'];
  const PARENT_KINDS=['parent','father','mother','biological_parent','adoptive_parent','parent_child'],PARTNER_KINDS=['spouse','partner','husband','wife','marriage'];
  // Resolve family roles once with the same rules for the catalogue, map and individual selection.
  function familyIndex(personBy,relationships,assessedLevel){
   const kind=r=>String(r.kind||'').toLowerCase(),add=(m,k,v)=>{if(!m.has(k))m.set(k,[]);m.get(k).push(v);};
   const parentsOf=new Map,childrenOf=new Map,partnersOf=new Map,siblingsOf=new Map;
   for(const r of relationships){if(assessedLevel(r)==='disproved'||r.subject_id===r.object_id||!personBy.has(r.subject_id)||!personBy.has(r.object_id))continue;const k=kind(r);
    if(PARENT_KINDS.includes(k)){add(parentsOf,r.subject_id,r);add(childrenOf,r.object_id,r.subject_id);}
    else if(PARTNER_KINDS.includes(k)){add(partnersOf,r.subject_id,r.object_id);add(partnersOf,r.object_id,r.subject_id);}
    else if(SIBLING_KINDS.includes(k)){add(siblingsOf,r.subject_id,r.object_id);add(siblingsOf,r.object_id,r.subject_id);}}
   // A parent is a father by the link's kind or the parent's recorded sex, as site.py's catalogue_facets reads it.
   const role=r=>{const k=kind(r),s=personBy.get(r.object_id)?.sex;return k==='father'||k!=='mother'&&s==='M'?'father':k==='mother'||s==='F'?'mother':'parent';};
   function relatives(id,includeSiblings=true){
    const parents=parentsOf.get(id)||[];
    const sibling=includeSiblings?new Set([...parents.flatMap(x=>childrenOf.get(x.object_id)||[]),...(siblingsOf.get(id)||[])]):new Set();sibling.delete(id);
    return {spouse:[...new Set(partnersOf.get(id)||[])],father:parents.filter(x=>role(x)==='father').map(x=>x.object_id),mother:parents.filter(x=>role(x)==='mother').map(x=>x.object_id),child:[...new Set(childrenOf.get(id)||[])],sibling:[...sibling]};
   }
   return {parentsOf,relatives};
  }

  // Keep the panel and its local data out of the initial page load.
  function peek(kind, value, label, caption) {
    const button = node('button',caption,caption?'preview-action':'preview-icon');
    button.type='button';
    button.title=caption || 'Preview without leaving this page';
    button.setAttribute('aria-label',(caption || 'Preview')+' · '+label);
    button.setAttribute('aria-haspopup','dialog');
    button.dataset.preview=kind;
    button.onclick=async () => {
      button.disabled=true;
      try {
        const open = await loadScript('assets/preview','GenealogyPreview',f=>typeof f==='function');
        button.disabled=false;
        if (button.isConnected) open(kind,value,button);
      } catch {
        const warning = node('span','Preview unavailable. Follow the full link.','meta');
        warning.setAttribute('role','status');
        button.replaceWith(warning);
      }
    };
    return button;
  }

  window.GenealogyReader = {peek, SIBLING_KINDS, PARENT_KINDS, PARTNER_KINDS, familyIndex, selection, readSelection, loadScript, readIndex, searchClient, node, anchor, fold, select, field, pager, download, storage, saveQuery, base, root, current, nav};
  const icon = (key, path = window.GENEALOGY_ICONS?.[key]) => {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('class', 'nav-icon');
    svg.setAttribute('viewBox', '0 0 20 20');
    svg.setAttribute('aria-hidden', 'true');
    const d = document.createElementNS(svg.namespaceURI, 'path');
    d.setAttribute('d', path || 'M4 10h12M10 4l6 6-6 6');
    svg.append(d);
    return svg;
  };
  function rail() {
    const sidebar = document.querySelector('.site-sidebar');
    const header = document.querySelector('.site-header');
    const links = sidebar.querySelector('nav');
    const sections = window.GENEALOGY_SECTIONS || {};
    const pageInfo = new Map(nav.map(row=>[row.u,row]));
    const here = links.querySelector('.nav-section a[aria-current]')?.dataset.view || view;
    const currentSection=links.querySelector('.nav-section > .nav-group')?.dataset.group;
    const shortcuts = links.querySelector('.nav-shortcuts');
    const phone = matchMedia('(max-width:760px)');
    // Enhance the public links in place in the same order as the first paint.
    const primary=[...links.querySelectorAll('.nav-home,a[data-group]')].map(a=>[
      a.dataset.group||'home',a.textContent.trim(),a.getAttribute('href').split('/').pop()
    ]);
    const disclosures = [];
    const menu = document.createDocumentFragment();
    for (const [key,label,path] of primary) {
      if (!pageInfo.has(path)) continue;
      const active = currentSection===key;
      const link = anchor(root+path,null,key==='home'?'nav-home':'nav-group');
      link.append(icon(key),node('span',label));
      link.setAttribute('aria-label',label);
      if (key==='home') link.dataset.view='overview';
      else link.dataset.group=key;
      if (key==='home' && view==='overview') link.setAttribute('aria-current','page');
      const entries = sections[key];
      if (!entries?.length) {
        if (active) link.setAttribute('aria-current',current===path?'page':'true');
        menu.append(link);
        continue;
      }
      const section = node('div',null,'nav-cluster'+(active?' nav-section':''));
      const open = node('button',null,'nav-disclosure');
      const list = node('ul');
      list.id = 'nav-' + key;
      open.type = 'button';
      open.setAttribute('aria-controls',list.id);
      open.append(icon('', 'M5 8l5 5 5-5'));
      section.append(link,open,list);
      menu.append(section);
      function populate() {
        for (const [url,title] of entries) {
          const li = node('li');
          const a = anchor(root + url, title);
          const [doc] = url.split(/[?#]/);
          const info = pageInfo.get(doc);
          if (url.startsWith('catalogue.html?')) {
            a.dataset.catalogueView = url.slice(url.indexOf('?')+1);
            li.className = 'nav-view';
          } else if (url.startsWith('tree.html#view=')) {
            a.dataset.jumpView = url.split('=')[1];
            if (here==='tree' && a.dataset.jumpView==='atlas') {
              a.dataset.view = 'tree';
              a.setAttribute('aria-current','page');
            }
          } else if (info && !url.includes('#')) {
            a.dataset.view=info.v;
            if (active && info.v===here) a.setAttribute('aria-current',current===doc?'page':'true');
          }
          if (key==='dna') {
            const sectionName = {'ydna.html':'Y-DNA study','ydna.html#compare':'Compare & research',
              'dna.html':'Published evidence','paternal-timeline.html':'Timeline'}[url];
            if (sectionName) li.append(node('span',sectionName,'nav-section-label'));
            if (doc==='ydna.html') {
              a.dataset.lineChapter=url.split('#')[1]||'dna-overview';
              if (current===doc) a.setAttribute('href','#'+a.dataset.lineChapter);
            }
          }
          if (current===doc && url.includes('#')) a.setAttribute('href',url.slice(url.indexOf('#')));
          li.append(a);list.append(li);
        }
      }
      function display(expanded) {
        if (expanded && !list.children.length) populate();
        list.hidden=!expanded;
        open.setAttribute('aria-expanded',String(expanded));
        open.setAttribute('aria-label',(expanded?'Hide ':'Show ')+label+' links');
      }
      open.onclick=()=>display(list.hidden);
      open.onkeydown = event => {
        if (event.key === 'ArrowDown') {
          event.preventDefault(); display(true); list.querySelector('a')?.focus();
        }
      };
      section.addEventListener('keydown', event => {
        if (event.key === 'Escape' && !list.hidden && !sidebar.classList.contains('menu-open')) {
          event.preventDefault(); display(false); open.focus();
        }
      });
      if (active) populate();
      const reset = () => display(active && !phone.matches);
      disclosures.push(reset);
      reset();
    }
    if (shortcuts) menu.append(shortcuts);
    links.replaceChildren(menu);
    const resetSections = () => disclosures.forEach(reset=>reset());
    phone.addEventListener('change',resetSections);
    sidebar.addEventListener('menuclosed',resetSections);
    const close = node('button','×','nav-close');
    close.type='button';
    close.setAttribute('aria-label','Close navigation');
    const scrim = node('button',null,'nav-scrim');
    scrim.type='button';scrim.tabIndex=-1;
    scrim.setAttribute('aria-label','Close navigation');
    sidebar.prepend(close);
    sidebar.after(scrim);
    const button = header.querySelector('#menu-toggle');
    button.prepend(icon('', 'M2 5h16M2 10h16M2 15h16'));
    const stamp = header.querySelector('.build-stamp');
    if (stamp) {
      const a = anchor(root + 'status.html', null);
      a.append(...stamp.childNodes);
      stamp.append(a);
    }
    const brand = sidebar.querySelector('.site-brand');
    brand.setAttribute('aria-label', brand.querySelector('.brand-name').textContent + ' home');
  }

  // The same links appear on a biography and every view that can honour
  // the selection. Keep global search and the sidebar collection-wide.
  function selection(source, profile, group) {
    const query = new URLSearchParams(location.search);
    const people = source?.people || [];
    let byID;
    const params = Object.fromEntries(['from','to','country'].map(key=>[key,query.get(key)]));
    const band = node('div', null, 'selected-person');
    const label = node('p', null, 'eyebrow');
    const filters = node('span', null, 'selection-filters');
    const overviewList = group?.area ? 'branches.html' : group?.place ? 'place-index.html' : 'family-groups.html';
    const all = anchor(root + (profile ? 'catalogue.html' : group?.overview ? overviewList : current),
      group?.area || profile?.article ? 'Clear selection & show all' : 'Show everyone', 'button');
    const tabs = node('nav');
    const scope = select([['','Just this person'],['family','Immediate family']]);
    scope.setAttribute('aria-label','People to include');
    scope.value = query.get('scope') === 'family' ? 'family' : '';
    const actions = node('div', null, 'selection-actions');
    actions.append(scope, all);
    band.append(label, actions, tabs);
    let person, index, members = null;
    function links() {
      if (!person && !group?.title) return;
      const terms = group ? new URLSearchParams({[group.key]:group.id}) : new URLSearchParams({person:person.id});
      if (!group && scope.value) terms.set('scope',scope.value);
      for (const [k,v] of Object.entries(params)) if (v) terms.set(k,v);
      const {from,to,country} = params;
      const dates = from && to ? from+'–'+to : from ? 'From '+from : to ? 'To '+to : '';
      filters.textContent = [dates,country].filter(Boolean).join(' · ');
      if (filters.textContent) label.append(filters);
      else filters.remove();
      if (profile) terms.set('fromPerson',profile.origin);
      const target = !group && (profile ? profile.article : source.site.people_urls[person.id]);
      const article = group ? group.url : target ? target + (scope.value ? '?scope=family' : '') : '';
      const tree = 'tree.html' + (profile ? '?fromPerson=' + profile.origin : '');
      const entries = [[article+'#main-content','Overview']];
      if (!group) entries.push([article+'#family-heading','Family']);
      else if (group.tree) entries.push([group.tree,'Family']);
      else if (group.area) entries.push([article+(group.id.startsWith('region-')?'#study-map':'#study-evidence'),'Families']);
      else if (group.place) entries.push(['catalogue.html?place='+encodeURIComponent(group.title),'People']);
      entries.push(
        ['map.html?'+terms,'Map'],['events.html?'+terms,'Life events'],
        ['records.html?'+terms,'Records']
      );
      if (nav.some(item=>item.u==='ydna.html')) entries.push(['ydna.html?'+terms+'#roots','DNA connections']);
      entries.push(['advanced-map.html?'+terms,'Advanced map'],['timeline.html?'+terms,'Timeline']);
      if (!group) {
        const id = encodeURIComponent(person.id);
        entries.push([tree+'#view=hourglass&person='+id,'Family tree']);
      }
      tabs.replaceChildren();
      for (const [path,title] of entries) {
        const link = anchor(path.startsWith('#') ? path : root + path, title);
        if (profile ? path==='#main-content' : path.split(/[?#]/)[0]===current && !(group?.overview && title!=='Overview')) link.setAttribute('aria-current','page');
        tabs.append(link);
      }
    }
    function includeFamily() {
      members = person ? new Set([person.id]) : new Set();
      if (!person || !scope.value || profile) return;
      index ||= familyIndex(byID,source.relationships || [],r => source.site.grade_confidence?.[r.grade] || r.confidence);
      for (const edge of index.parentsOf.get(person.id)||[]) members.add(edge.object_id);
      for (const ids of Object.values(index.relatives(person.id))) for (const id of ids) members.add(id);
    }
    function pick(id) {
      if (group) {
        saveQuery({[group.key]:'',...(group.alias?{[group.alias]:''}:{})});
        group = null;
      }
      if (!id) {
        person = members = null;
        scope.value = '';
        band.remove();
        return;
      }
      if (!profile) byID ||= new Map(people.map(p => [p.id,p]));
      person = profile || byID.get(id);
      if (!person) {
        const matches = people.filter(p => p.external_id===id || p.alternate_ids?.includes(id));
        if (matches.length===1) person = matches[0];
      }
      includeFamily();
      scope.hidden = !person;
      label.replaceChildren(person ? 'Selected person ' : 'Person unavailable in this edition');
      tabs.setAttribute('aria-label', 'Explore this person');
      tabs.replaceChildren();
      if (person) {
        label.append(node('strong',profile?.title || person.display_name || person.names?.[0]?.value || person.id));
        if (person.external_id || person.id) label.append(' · ' + (person.external_id || person.id));
        links();
      }
      if (!band.isConnected) {
        const notebook = profile && document.querySelector('.notebook-account')?.closest('.dossier-layout');
        if (notebook) {
          const more = node('details',null,'profile-views');
          more.append(node('summary','Explore this person and their family'),band);
          more.open = Boolean(scope.value || filters.textContent);
          notebook.before(more);
        } else document.querySelector('.site-header').after(band);
      }
    }
    const api = {
      get id() {return person?.id || '';},
      get members() {return members;},
      get place() {return group?.place;},
      get alias() {return group?.alias;},
      matches(ids,locations) {
        if (group?.place && locations) return locations.includes(group.place);
        if (!members) return true;
        for (const id of ids || []) if (members.has(id)) return true;
        return false;
      },
      update(values) {
        if (Object.keys(values).every(k => params[k]===values[k])) return;
        Object.assign(params,values);
        links();
      },
      clear() {
        if (!members) return;
        pick('');
        saveQuery({person:'',scope:''});
      },
      pick
    };
    scope.onchange = () => {
      includeFamily();
      links();
      saveQuery({scope:scope.value,page:''});
      api.onchange?.();
    };
    all.onclick = e => {
      if (profile || group?.overview || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
      e.preventDefault();
      api.clear();
      api.onchange?.();
    };
    if (group) {
      members = group.members;
      scope.hidden = true;
      label.textContent = group.title ? 'Selected group ' : 'Group unavailable in this edition';
      if (group.title) label.append(node('strong',group.title));
      const region = group.area && group.id.startsWith('region-');
      if (group.overview && group.area && !region && document.getElementById('county-study')) {
        band.classList.add('study-selection');
        label.className = 'sr-only';
      } else if ((group.key==='familyGroup' || group.area) && group.title) {
        const scopeName = region ? 'region' : group.area ? 'study' : 'family';
        label.append(node('span','These views follow the selected '+scopeName+'. Use the main menu to browse the whole collection.','selection-help'));
      }
      tabs.setAttribute('aria-label','Explore this group');
      links();
      const intro = group.overview && group.place && document.querySelector('.place-hero .place-origin');
      if(intro){
        band.classList.add('place-links');
        tabs.setAttribute('aria-label','Explore this place');
        band.replaceChildren(tabs);
        const fallback=intro.parentElement.querySelector('nav.reader-links');
        const region=fallback?.lastElementChild;
        if(region)tabs.append(region);
        fallback?.remove();
        tabs.firstElementChild.remove();
        tabs.querySelector('a[href*="map.html?"]')?.classList.add('button');
        tabs.append(all);
        intro.before(band);
      }else document.querySelector('.site-header').after(band);
    } else pick(profile?.id || query.get('person'));
    return api;
  }

  // Look up a branch by the same key as its family page. Resolve places
  // by ID or page slug so two settlements with the same name stay distinct.
  async function selectedGroup(key, id, source) {
    const group = {key,id,members:new Set()};
    if (!source) return group;
    if (key==='studyGroup') {
      if(!/^(?:s|region)-[0-9a-f]{64}$/.test(id))return group;
      const path=(id.startsWith('s-')?'studies/':'branches/')+id+'.html';
      let rows;
      try {rows=await loadScript('data/map-studies','GENEALOGY_MAP_STUDIES',v=>!!v && typeof v==='object');}
      catch {return group;}
      if(!Object.hasOwn(rows,path))return group;
      const [title,ids]=rows[path];
      return {...group,title,url:path,area:true,members:new Set(ids)};
    }
    if (key==='familyGroup') {
      let rows;
      try {rows=await loadScript('data/map-families','GENEALOGY_MAP_FAMILIES');}
      catch {return group;}
      const family = rows.find(r => r[0]===id);
      if (!family) return group;
      group.title = family[1];
      group.url = 'branches/g-'+id+'.html';
      group.members = new Set(family[2]);
      const head = family[2].find(pid=>source.site.people_urls[pid]==='people/p-'+id+'.html');
      if (head) group.tree='tree.html#view=branches&person='+encodeURIComponent(head);
      return group;
    }
    const routes = {...source.site.place_urls,...source.site.place_routes};
    const place = source.places.find(p=>p.id===id) || source.places.find(p=>routes[p.id]==='places/'+id+'.html');
    if (!place) return group;
    group.title = place.name;
    group.place = place.id;
    group.url = routes[place.id];
    const events = new Set();
    for (const event of source.events) if (event.place_id===place.id) {
      events.add(event.id);
      for (const pid of event.participant_ids || []) group.members.add(pid);
    }
    for (const p of source.people) if (p.event_ids?.some(e=>events.has(e))) group.members.add(p.id);
    return group;
  }
  async function readSelection(source) {
    const query=new URLSearchParams(location.search);
    const study = query.get('studyGroup');
    const family = query.get('familyGroup') || (!['advanced-map','ydna','dna'].includes(view) && query.get('branch'));
    const legacy = query.get('place');
    // Records also accepts a free-text place search. Only a place ID
    // or its public page slug can select a place from that address.
    const place = query.get('placeGroup') || (view==='records'
      ? query.get('place_id') || (/^(?:pl-[0-9a-f]{64}$|place:)/.test(legacy) && legacy) : legacy);
    const person = query.get('person');
    if (!person && !family && !place && !study) return source ? selection(source) : null;
    if (!source) {
      try {
        source = await loadScript('data/site-data','GENEALOGY_SITE_DATA',s => Array.isArray(s?.people));
      } catch { /* Leave an unavailable selection empty until cleared. */ }
    }
    let group;
    if (!person) {
      if (study) return selection(source,null,await selectedGroup('studyGroup',study,source));
      group = family ? await selectedGroup('familyGroup',family,source) : await selectedGroup('placeGroup',place,source);
      if (!group.title && place && !query.has('placeGroup') && !family) return source ? selection(source) : null;
      if (family && !query.has('familyGroup')) group.alias='branch';
      if (!family && !query.has('placeGroup')) group.alias=view==='records'&&query.has('place_id')?'place_id':'place';
    }
    return selection(source,null,group);
  }

  function groupOverview() {
    const family = current.match(/^branches\/g-([0-9a-f]{64})\.html$/);
    const place = current.match(/^places\/(pl-[0-9a-f]{64})\.html$/);
    const study=document.body.dataset.studyGroup;
    if (!family && !place && !study) return;
    const title=document.querySelector('main h1').textContent;
    if (study) {
      selection(null,null,{key:'studyGroup',id:study,title,url:current,overview:true,area:true});
      return;
    }
    const tree = document.querySelector('main .reader-links a[href*="tree.html#view=branches"]');
    const group = {key:family?'familyGroup':'placeGroup', id:(family||place)[1], title,
      url:current, overview:true, place:!!place, tree:tree?.getAttribute('href').replace(/^\.\.\//,'')};
    selection(null,null,group);
  }

  function selectedPerson() {
    const archive = document.querySelector('.archive-heading[data-archive-person]');
    const id = document.body.dataset.personId || archive?.dataset.archivePerson;
    const previous = storage.key('previous-profile');
    let from = new URLSearchParams(location.search).get('fromPerson');
    // Preserve existing bookmarks and the original browser back stack. A
    // return link only follows a click in this tab to this exact reader page.
    try {
      const recent=JSON.parse(sessionStorage.getItem(previous));
      sessionStorage.removeItem(previous);
      if (!from&&recent?.path===current&&Date.now()-recent.time<60000) from=recent.id;
    } catch { /* Direct links also work with browser storage disabled. */ }
    const crumb = document.querySelector('.site-breadcrumb ol');
    if (!id && from && /^[0-9a-f]{64}$/.test(from)) {
      const back = node('li');
      const profile='people/p-'+from+'.html';
      const member=document.querySelector(`.study-links a[href$="${profile}"]`);
      const label=member?'Back to '+member.textContent.trim():'Back to biography';
      if (member) member.closest('li')?.classList.add('study-origin');
      back.append(anchor(root+profile,label));
      crumb.prepend(back);
    }
    if (!id) return;
    const title = document.querySelector('main h1').textContent;
    // A detached archive belongs to a biography, including its paginated continuations.
    const article = archive?.querySelector('.reader-links a').getAttribute('href').slice(root.length);
    const origin = (article || current).slice('people/p-'.length, -5);
    document.querySelector('main').addEventListener('click',e=>{
      const a=e.target.closest('a[href]');
      if (!a||e.defaultPrevented||e.metaKey||e.ctrlKey||e.altKey||e.shiftKey||a.download||a.target) return;
      const url=new URL(a.href);
      if (url.origin!==base.origin||!url.pathname.startsWith(base.pathname)||url.pathname===location.pathname||
          !url.pathname.endsWith('.html')) return;
      try {sessionStorage.setItem(previous,JSON.stringify({path:url.pathname.slice(base.pathname.length),time:Date.now(),id:origin}));}
      catch { /* Optional navigation history. */ }
    });
    selection(null, {id,title,origin,article});
    if (archive) archive.querySelector('h1').classList.add('sr-only');
  }

  // Each group reuses the public list's links, dates and evidence. Inferred
  // siblings have a shared parent but no independent assessment to display.
  function familyTables(family) {
    if (!family) return;
    const columns=['Person and dates','Relationship','Current assessment','Why this relationship is shown'];
    for (const heading of family.querySelectorAll(':scope > h3')) {
      const intro=[];
      let list=heading.nextElementSibling;
      while (list&&!list.matches('h3,ul')) {intro.push(list);list=list.nextElementSibling;}
      if (!list?.matches('ul.record-list')) continue;
      const rows=[...list.children],names=[];
      const details=node('details',null,'relation-group');
      details.open=true;
      if (list.classList.contains('rejected-links')) details.classList.add('rejected-links');
      const table=node('table'),head=table.createTHead().insertRow(),body=table.createTBody();
      table.setAttribute('aria-label',heading.textContent);
      for (const label of columns) {
        const th=node('th',label);th.scope='col';head.append(th);
      }
      for (const item of rows) {
        const tr=body.insertRow();
        const [person,relation,assessment,reason]=columns.map(label=>{
          const cell=tr.insertCell();cell.dataset.label=label;return cell;
        });
        const role=item.querySelector('.family-role');
        relation.append(role);
        for (const child of [...item.childNodes]) {
          if (child.nodeType===Node.TEXT_NODE&&!child.textContent.trim()) continue;
          if (child.matches?.('.badge,.assessment-change')) assessment.append(child);
          else if (child.matches?.('p,details')) reason.append(child);
          else person.append(child);
        }
        names.push(person.querySelector('a')?.textContent||person.textContent);
        if (!assessment.childNodes.length) {
          assessment.append(node('span','No separate assessment','meta'));
          reason.append(node('span',role.textContent,'meta'));
          role.textContent='Sibling';
        } else if (!reason.childNodes.length) {
          reason.append(node('span','No supporting notes listed','meta'));
        }
      }
      const summary=node('summary',heading.textContent);
      summary.append(node('span',rows.length,'count'),
        node('span',names.slice(0,2).join(', ')+(names.length>2?` and ${names.length-2} more`:''),'meta'));
      heading.replaceWith(details);
      details.append(summary,...intro,table);
      list.remove();
    }
  }

  function archiveSections(body, resources, tools) {
    const key = resources.find(row => row.dataset.archiveSource)?.dataset.archiveSource;
    const downloads = node('div', null, 'profile-tools');
    for (const row of resources) for (const link of row.querySelectorAll('a')) {
      (link.hasAttribute('download') ? downloads : tools).append(link);
    }
    function disclosure(id, title, render) {
      const panel = node('details', null, 'archive-panel'), preview = node('div');
      panel.id = id;
      panel.append(node('summary', title));
      if (id==='research-data') panel.append(downloads);
      panel.append(preview);
      body.append(panel);
      if (!key) return;
      async function reveal() {
        if (!panel.open || panel.hasAttribute('aria-busy')) return;
        panel.setAttribute('aria-busy','true');
        try {
          const data = await loadScript('data/dossiers/'+key, 'GENEALOGY_ARCHIVE_'+key.replace('-','_'),
            row => !!row?.person && Array.isArray(row.excerpts));
          preview.replaceChildren();
          render(preview, data);
          panel.removeEventListener('toggle', reveal);
        } catch {
          preview.textContent = 'This preview could not be opened. Use the links above, or close and reopen to retry.';
        } finally { panel.removeAttribute('aria-busy'); }
      }
      panel.addEventListener('toggle', reveal);
    }
    if (key) {
      body.append(node('p','Earlier notes can differ from the current profile. Check each conclusion against its sources.','archive-note'));
      disclosure('original-notes','Research notes as originally written',(el, {person, excerpts}) => {
        if (person.notes) el.append(node('p',person.notes,'preserve-lines'));
        for (const [heading, lines] of excerpts) {
          el.append(node('h3',heading));
          for (const [label, text] of lines) {
            if (label) el.append(node('strong',label));
            el.append(node('p',text,'preserve-lines'));
          }
        }
        if (!el.childElementCount) el.append(node('p','Follow Original research notes for the linked studies and family comparisons.'));
      });
    }
    if (downloads.childElementCount) {
      disclosure('research-data','Research data and downloads',(el, {person}) => {
        const data = node('pre', JSON.stringify(person,null,2), 'archive-json');
        data.tabIndex = 0;
        data.setAttribute('role','region');
        data.setAttribute('aria-label','Public person fields');
        el.append(node('p','Public person fields from the profile download','meta'),data);
      });
    }
  }

  // Give the long, linear fallback biography the same reading order and
  // deep links as its sectioned edition. Move original elements so evidence
  // tables, navigation and correction links keep their handlers.
  // Read the same public names, grades and reasons as the family table. Keep
  // competing links separate and never promote a search suggestion to a parent.
  function familyQuestion(hero,profile,title) {
    const person=document.body.dataset.personId;
    if (!hero || !person) return;
    const box=node('section');
    box.id='family-question';
    const heading=node('h2',`Who was ${title}’s father?`);
    heading.id='father-question';
    box.setAttribute('aria-labelledby',heading.id);
    box.append(heading);
    const fathers=profile.querySelectorAll('.family-summary [data-birth-father]');
    if (!fathers.length) box.append(node('p','No father is named in the current public family links.'));
    for (const role of fathers) {
      const row=role.closest('li'), name=role.nextElementSibling;
      const paragraph=node('p'), summary=node('strong');
      summary.append(name.cloneNode(true));
      for (const label of row.querySelectorAll(':scope > .evidence-badge')) {
        const badge=label.cloneNode(true);
        badge.querySelector('.badge-glyph')?.remove();
        summary.append(' · '+badge.textContent.trim());
      }
      paragraph.append(summary);
      const reason=row.querySelector('.link-reason')?.textContent.replace(/^Reason:\s*/,'');
      if (reason) paragraph.append(node('br'),reason.split(/(?<=[.!?])\s+(?=[A-Z])/)[0]);
      else if (row.querySelector('.evidence-badge[href$="#confidence-tree-link"]'))
        paragraph.append(node('br'),'This tree link has no individual evidence assessment.');
      box.append(paragraph);
    }
    const actions=node('p');
    const link=(href,label)=>{
      if (actions.childElementCount) actions.append(' · ');
      actions.append(anchor(href,label));
    };
    const origin=current.slice('people/p-'.length,-5);
    const withReturn=href=>{
      const url=new URL(href,location.href);
      url.searchParams.set('fromPerson',origin);
      return url.href;
    };
    link('#family-heading','Read the evidence');
    if (profile.querySelector('#parent-candidates')) link('#parent-candidates','Review possible parents');
    const question=document.querySelector('.profile-question');
    if (question) {
      question.id='next-checks-account';
      link('#next-checks-account','What could change the answer?');
    }
    const tree=hero.querySelector('#profile-tree-links a[href*="view=hourglass"]') ||
      hero.querySelector('#profile-tree-links a[href*="view=atlas"]');
    if (tree) link(withReturn(tree.href),profile.querySelector('[data-competing-parents]')?
      'Compare parent theories in the family tree':'See the family tree');
    link(withReturn(root+'records.html?'+new URLSearchParams({person})),'Find records for '+title);
    const studies=profile.querySelectorAll('#studies + ul > li > a[href*="studies/"]');
    for (const study of [...studies].slice(0,3)) link(withReturn(study.href+'#study-families'),study.textContent);
    if (studies.length>3) link('#studies','All related studies');
    box.append(actions);hero.after(box);
  }

  function biography() {
    const profile = document.querySelector('.dossier-body');
    if (!profile) return;
    const title = document.querySelector('main h1').textContent.trim();
    const hero=document.querySelector('.dossier-hero');
    familyQuestion(hero,profile,title);
    const hasNarrative=!!document.querySelector('.notebook-account');
    const external=[...profile.querySelectorAll('#external + ul a[data-profile-shortcut]')];
    if (!external.length) {
      const other=profile.querySelector('#external + ul a[href^="http"]:not([data-provider])');
      if(other)external.push(other);
    }
    const trees=hero?.querySelector('#profile-tree-links');
    if(trees){
      // Keep the destinations and counts readable without scripts. Share
      // the icons and longer explanations across all profile pages.
      const titles={sun:'One ring per generation',hourglass:'Ancestors above and descendants below',
        atlas:'Find this person in the whole tree',lanes:'See this person on the family timeline'};
      trees.setAttribute('aria-label','Family tree views for '+title);
      trees.prepend(node('span','In the family tree'));
      for(const link of trees.querySelectorAll('a')){
        const mode=new URLSearchParams(link.hash.slice(1)).get('view');
        link.classList.add('tree-'+mode);
        link.title=titles[mode];
        link.prepend(icon(mode==='atlas'?'family':mode));
      }
    }
    const actions=hero?.querySelector('.explore');
    const profileLinks=external.map(link=>{
      const profileLink=link.cloneNode(true);
      profileLink.classList.add('external-profile');
      if (link.dataset.provider) profileLink.textContent='View on '+link.dataset.provider;
      profileLink.title='Open external profile in a new tab';
      return profileLink;
    });
    for (const a of profile.querySelectorAll('.pending-profile a')) {
      a.target='_blank';a.rel='noopener noreferrer';
    }
    const sidebar=hero?.querySelector('.dossier-actions');
    if (actions&&sidebar&&trees) {
      // Preserve the static reading order when scripts are unavailable. In
      // the interactive edition bring the identity and tree links together.
      const id=hero.querySelector('.record-id'),kicker=hero.querySelector('.eyebrow');
      if (id&&kicker) {
        kicker.append(' · ',id.textContent.replace(/^Record ID: /,''));
        id.remove();
      }
      const side=node('div',null,'dossier-side');
      const finding=hero.querySelector('.latest-finding');
      if (finding) side.append(finding);
      const guide=node('p',null,'profile-guide');
      guide.append(anchor(root+'evidence.html','How to read the evidence'),' · ',
        anchor('#archive-tools','Original notes and downloads'));
      side.append(guide,sidebar);hero.append(side);
      hero.classList.add('profile-heading');
      if(hasNarrative){
        hero.querySelector('.lifespan')?.classList.add('lead');
        const destinations=node('div',null,'profile-destinations');
        destinations.append(...profileLinks);
        const family=actions.querySelector('a[href*="view=branches"]');
        if(family){family.textContent='Explore family';destinations.append(family);}
        const atlas=actions.querySelector('a[href*="view=atlas"]');
        if(atlas && atlas.href===trees.querySelector('.tree-atlas')?.href)atlas.remove();
        trees.before(destinations);
        const tools=node('details',null,'more-profile-links');
        actions.before(tools);
        tools.append(node('summary','More profile links'),actions);
      }else actions.after(...profileLinks);
    }
    const tabs = document.querySelector('.dossier-layout .page-sections ol');
    const resources = [...profile.querySelectorAll('.dossier-data,.dossier-material')];
    for (const row of resources) row.remove();
    const active = new Set([...tabs?.querySelectorAll('a')||[]].map(a=>a.hash.slice(1)));
    const groups = new Map();
    let group;
    for (const child of [...profile.children]) {
      if (child.matches('h2[id],section.family-summary,section#sources,section#parent-candidates,section#similar-people')) {
        group = child.matches('section.family-summary')?'family-heading':child.id;
        groups.set(group,[]);
      }
      if (group) groups.get(group).push(child);
    }
    const outline = [];
    function section(id,keys,label,navTitle,anchorId=id) {
      const entries=keys.filter(k=>groups.has(k));
      const listed=entries.some(k=>active.has(k)||k==='sources'||k==='parent-candidates'||k==='similar-people');
      const hash=location.hash.slice(1);
      const requested=id!=='research-findings'&&(id===hash||entries.includes(hash));
      if (id!=='family'&&id!=='overview'&&!listed&&!requested) {
        for (const k of entries) {
          for (const child of groups.get(k)) child.remove();
          groups.delete(k);
        }
        return;
      }
      if (!entries.length) return;
      const wrapper=node(id==='archive-tools'?'details':'section',null,'profile-section');
      // #sources already belongs to the original citation list.
      if (!entries.includes(id)) wrapper.id=id;
      const first=groups.get(entries[0])[0];
      const heading=first.matches('h2')?first:first.querySelector('h2');
      if (label&&heading) heading.textContent=label;
      if (heading) wrapper.setAttribute('aria-labelledby',heading.id);
      for (const key of entries) {
        wrapper.append(...groups.get(key));
        groups.delete(key);
      }
      profile.append(wrapper);
      if (listed) outline.push([anchorId,navTitle]);
      return wrapper;
    }
    const overview=section('overview',['names','biography'],'About '+title,'About');
    section('connected-pages',['connected'],'Connected pages','Connected pages');
    section('research-findings',['research','studies'],'What the research found','Findings and studies');
    const family=section('family',['family-heading','relationships'],'Family and relationships','Family');
    familyTables(family?.querySelector('.family-summary'));
    const timeline=section('timeline',['events'],'Life and records','Events','events');
    const sources=section('source-reading',['sources','claims'],'','Sources and evidence');
    const notebook=sources?.querySelector('[data-notebook]');
    if(notebook){
      async function openNotebook(){
        if(!notebook.open||notebook.hasAttribute('aria-busy'))return;
        notebook.setAttribute('aria-busy','true');
        const body=notebook.querySelector('[data-notebook-body]');
        const read=(key,valid)=>loadScript('data/notebooks/'+key,'GENEALOGY_NOTEBOOK_'+key.replace('-','_'),valid);
        try{
          const [show,rows]=await Promise.all([
            loadScript('assets/source-notebook','GenealogySourceNotebook',fn=>typeof fn==='function'),
            read(notebook.dataset.notebook)]);
          show(body,rows,{node,anchor,fold,read,root});
          notebook.removeEventListener('toggle',openNotebook);
        }catch{
          body.replaceChildren(node('p','The notebook could not be loaded. Close and reopen to try again.'));
        }finally{notebook.removeAttribute('aria-busy');}
      }
      notebook.addEventListener('toggle',openNotebook);
      openNotebook();
    }
    section('suggested-update',['updates'],'','Suggested update');
    if (timeline) {
      const dates=node('details',null,'section-details');
      const label=node('summary','Explore the dated records');
      label.append(node('small','Chronology, roles and locations'));
      dates.append(label,node('h3','Historical chronology'));
      // The inline register is a preview. Link back only to an entry actually
      // present on this page, using its exact public record address.
      const register=new Map([...profile.querySelectorAll('#source-register li[id] h3 a')]
        .map(a=>[a.href,a.closest('li').id]));
      for(const record of timeline.querySelectorAll('.event-reference > a')){
        const target=register.get(record.href);
        if(!target)continue;
        const jump=node('a','Source register');
        jump.href='#'+target;
        record.before(jump,' · ');
      }
      const heading=timeline.querySelector('#events');
      for (const child of [...timeline.children]) if (child!==heading) dates.append(child);
      timeline.append(dates);
    }
    for (const key of ['research-log','external']) {
      if (!active.has(key) && location.hash!=='#'+key) {
        for (const child of groups.get(key)||[]) child.remove();
        groups.delete(key);
      }
    }
    const archive=section('archive-tools',['parent-candidates','similar-people','research-log','external'],'','Archive tools')||node('details',null,'profile-section');
    if (!archive.id) {
      archive.id='archive-tools';profile.append(archive);
    }
    for (const blocks of groups.values()) profile.append(...blocks);
    const tools=node('div',null,'profile-tools'),records=[...sources?.querySelectorAll('.profile-records li')||[]];
    const add=(label,fn)=>{
      const b=node('button',label);b.type='button';b.addEventListener('click',fn);tools.append(b);return b;
    };
    const msg=node('p',null,'hint');msg.setAttribute('role','status');
    async function copy(value,label) {
      try {await navigator.clipboard.writeText(value);msg.textContent=label+' copied.';}
      catch {
        const area=node('textarea');area.setAttribute('aria-label',label);area.value=value;area.readOnly=true;
        msg.replaceChildren(area);area.focus();area.select();
      }
    }
    const canonical=document.querySelector('link[rel=canonical]')?.href;
    add('Copy profile link',()=>copy(canonical||location.href.split(/[?#]/)[0],'Profile link'));
    if (records.length) {
      const reading=records.map(item=>[...item.querySelectorAll('.profile-date,h3,p')].map(n=>n.textContent).join(' · '));
      add('Copy listed citations',()=>copy([title,...reading].join('\n'),'Citations'));
    }
    add('Print biography',()=>window.print());
    const h=node('summary','Original notes and downloads');h.id='profile-tools-title';
    archive.classList.add('dossier-archive');
    const archiveBody=node('div',null,'archive-body');
    archiveBody.append(tools,msg);
    archiveSections(archiveBody,resources,tools);
    archiveBody.append(...archive.children);
    archive.setAttribute('aria-labelledby',h.id);archive.append(h,archiveBody);
    const openedForPrint=[];
    window.addEventListener('beforeprint',()=>{
      for (const el of profile.querySelectorAll('details:not([open])')) {openedForPrint.push(el);el.open=true;}
    });
    window.addEventListener('afterprint',()=>{for (const el of openedForPrint.splice(0)) el.open=false;});
    if (!outline.some(([k])=>k==='archive-tools')) outline.push(['archive-tools','Archive tools']);
    if (overview) {
      const facts=node('dl',null,'dossier-facts');
      const vital=hero?.querySelector('.vitals');
      if (vital) {
        for (const item of vital.children) {
          const label=item.querySelector('dt'),value=item.querySelector('dd');
          if (label) label.textContent=({Born:'Birth',Died:'Death'})[label.textContent]||label.textContent;
          if (value) item.classList.add('dossier-fact');
        }
        facts.append(...vital.children);vital.remove();
      } else {
        for (const key of ['Birth','Death']) {
          const cell=node('div',null,'dossier-fact');
          cell.append(node('dt',key),node('dd','Not recorded'));facts.append(cell);
        }
      }
      const places=new Map();
      for (const a of [...facts.querySelectorAll('dd a'),...timeline?.querySelectorAll('a[href*="places/"]')||[]])
        if (!places.has(a.href)) places.set(a.href,a);
      const locality=node('div',null,'dossier-fact'),area=node('dd');
      locality.append(node('dt','Locality'),area);
      if (places.size) {
        const localityLine=node('p',null,'profile-locality');
        localityLine.append(places.values().next().value.cloneNode(true));
        (hero?.querySelector('.profile-destinations')||trees)?.before(localityLine);
        let i=0;
        for (const a of [...places.values()].slice(0,3)) {if (i++) area.append(', ');area.append(a.cloneNode(true));}
        if (places.size>3) area.append(' and ',anchor('#events',(places.size-3)+' more'));
      } else area.textContent='Not recorded';
      const recorded=hero?.querySelector('.research-date')?.textContent.replace(/^Research last recorded\s*/i,'');
      const latest=node('div',null,'dossier-fact');
      latest.append(node('dt','Last research entry'),node('dd',recorded||'Not dated'));
      facts.append(locality,latest);
      const lead=hero?.querySelector('.lead.intro');
      if (lead) overview.querySelector('h2').after(lead,facts);else overview.querySelector('h2').after(facts);
      const recordedSex=hero?.querySelector('.recorded-sex');
      if(recordedSex)facts.after(recordedSex);
      const parent=document.querySelectorAll('#family-question p>strong');
      if(hasNarrative && parent.length===1 && !profile.querySelector('[data-competing-parents]')){
        const assessment=node('p',null,'profile-parent');
        assessment.append(node('span','Recorded father'),anchor('#family-question',parent[0].textContent));
        hero.querySelector('.profile-destinations')?.before(assessment);
      }
      const update=hero?.querySelector('.latest-finding');
      if (update && hero.querySelector('.profile-document')) facts.after(update);
      const suggestions=sidebar?.querySelectorAll('.correction-link,.suggest-correction');
      if (suggestions?.length) {
        const links=node('div',null,'profile-corrections');
        links.append(...suggestions);
        overview.append(links);
      }
      const stats=node('dl',null,'profile-facts');
      const collect=(label,n,url)=>{
        if (!n) return;
        const cell=node('div'),value=node('dd');
        value.append(anchor(url,String(n)));cell.append(node('dt',label),value);stats.append(cell);
      };
      collect('Life events',timeline?.querySelectorAll('[data-event-id]').length,'#events');
      collect('Listed sources',records.length,'#sources');
      collect('Connected collections',profile.querySelectorAll('.connected-group').length,'#connected-pages');
      collect('Family links',profile.querySelectorAll('#relationships + ul > li').length,'#family');
      if (stats.children.length) overview.append(stats);
    }
    if (tabs) {
      tabs.replaceChildren(...outline.map(([id,label])=>{
        const li=node('li');li.append(anchor('#'+id,label));return li;
      }));
    }
    // Older family and research pages linked to sections that have since moved
    // into disclosures. A person may have no public findings or proposed edits.
    const aliases={
      'wikitree-update':['updates','archive-tools'], 'research-update':['updates','archive-tools'],
      research:['research-findings','overview'], 'research-findings':['overview'],
      'parents-account':['family-heading'],
      'full-research':['source-notebook','research-findings','overview'], 'imported-identity':[outline.some(([id])=>id==='family')?'family':'overview'],
      sources:['source-reading'], 'source-register':['sources','source-notebook'], about:['overview'],
      'review-provenance':['archive-tools'], 'research-tools':['archive-tools'], 'original-notes':['archive-tools']
    };
    const move=()=>{
      const key=location.hash.slice(1);
      const targets=Object.hasOwn(aliases,key)?[key,...aliases[key]]:[key];
      const resolved=targets.map(id=>document.getElementById(id)).find(el=>el&&profile.contains(el));
      if (resolved) {
        let revealed=false;
        for (let el=resolved;el&&el!==profile;el=el.parentElement) {
          if (el.matches('details:not([open])')) {el.open=true;revealed=true;}
        }
        if (resolved.id==='updates'||resolved.id==='suggested-update') {
          const first=profile.querySelector('.profile-update-disclosure');
          if (first&&!first.open) {first.open=true;revealed=true;}
        }
        if (key==='sources'||key==='source-reading') {
          const register=sources?.querySelector('.profile-register');
          if(register&&!register.open){register.open=true;revealed=true;}
        }
        if (key==='timeline'||key==='events') {
          const content=timeline?.querySelector('.section-details');
          if (content&&!content.open) {content.open=true;revealed=true;}
        }
        if (revealed||!document.getElementById(key)) resolved.scrollIntoView({block:'start'});
        const section=resolved.closest('.profile-section');
        for (const a of tabs?.querySelectorAll('a')||[]) {
          if (section?.contains(document.getElementById(a.hash.slice(1)))) a.setAttribute('aria-current','location');
          else a.removeAttribute('aria-current');
        }
      }
    };
    for (const area of [tabs,hero,profile.querySelector('.finding-contents')]) area?.addEventListener('click',e=>{
      if (e.target.closest('a')?.hash===location.hash) move();
    });
    window.addEventListener('hashchange',move);
    move();
  }

  function corrections() {
    if (view !== 'corrections') return;
    const template = document.getElementById('feedback-template');
    const copy = document.getElementById('feedback-copy');
    const status = document.getElementById('feedback-result');
    if (!template || !copy || !status) return;
    const send=document.querySelector('a[data-feedback-email]');
    const address=send?.getAttribute('href').split('?')[0];
    const params=new URLSearchParams(location.search);
    const read=key=>(params.get(key)||'').replace(/[\u0000-\u001f\u007f]+/g,' ').trim().slice(0,320);
    const study=read('study'),question=read('question'),person=read('person'),profile=read('profile');
    const path=read('page').replace(/^\//,'');
    const pagePath=/^(?:people\/p|branches\/g|studies\/s|queue\/q|subjects\/s|references\/r)-[a-f0-9]{64}\.html(?:#[a-z][\w-]*)?$/.test(path)?path:'';
    const heading=document.getElementById('feedback-person-line');
    const canonical=document.querySelector('link[rel="canonical"]')?.href;
    const publicBase=canonical||(/^https?:$/.test(location.protocol)?base:null);
    const [recordPrompt,pagePrompt,...prompts]=template.value.split('\n\n');
    const contextLinks=node('span');
    heading?.append(contextLinks);
    let edited=false,subject=study||person||question||profile||document.title;
    function sync(){
      copy.disabled=!template.value.trim();
      if (send) {
        const message=new URLSearchParams({subject,body:template.value});
        send.href=address+'?'+message.toString().replaceAll('+','%20');
      }
    }
    function fill(row) {
      const origin=pagePath||row?.url;
      const personLabel=row?row.name+' ('+row.id+')':person;
      const context=[
        study&&'Study · '+study,question&&'Research question · '+question,
        profile&&'Linked profile · '+profile,personLabel&&'Person · '+personLabel,
        origin&&'Page · '+(publicBase?new URL(origin,publicBase).href:origin)
      ].filter(Boolean);
      if (heading&&context.length){
        heading.hidden=false;
        document.getElementById('feedback-person').textContent=[study,question,personLabel,profile].filter(Boolean).join(' · ');
        contextLinks.replaceChildren();
        if(origin)contextLinks.append(' ',anchor(origin,'Open the original page'));
        if(row?.profile_urls){
          const external=row.profile_urls[profile||person]||Object.values(row.profile_urls)[0];
          if(typeof external==='string'&&/^https?:\/\//.test(external)){
            const a=anchor(external,'Open the linked profile');
            a.target='_blank';a.rel='noopener noreferrer';contextLinks.append(' · ',a);
          }
        }
      }
      if (!edited&&context.length) {
        const questions=[...prompts];
        if(!origin) questions.unshift(pagePrompt);
        if(!personLabel&&!profile) questions.unshift(recordPrompt);
        template.value=[context.join('\n'),...questions].join('\n\n');
        subject=study||personLabel||question||profile||document.title;
      }
      sync();
    }
    copy.hidden=false;
    fill(null);
    async function publicPeople() {
      if (heading?.dataset.index !== 'site') return loadScript('data/people-index','GENEALOGY_PEOPLE_INDEX');
      // The standard edition shares its public person data with
      // the selection bar. The directory edition also has profile links.
      const data=await loadScript('data/site-data','GENEALOGY_SITE_DATA',s=>Array.isArray(s?.people));
      return data.people.map(p=>({
        id:p.id,name:p.display_name||p.names?.[0]?.value||p.id,url:data.site.people_urls[p.id],
        profile_ids:[p.external_id,...(p.alternate_ids||[])].filter(Boolean)
      }));
    }
    if(person||profile)publicPeople().then(rows=>{
      const key=(person||profile).toLowerCase();
      const exact=rows.find(r=>r.id===(person||profile));
      const matches=exact?[exact]:rows.filter(r=>[r.id,...(r.profile_ids||[])].some(v=>v.toLowerCase()===key));
      if(matches.length===1) fill(matches[0]);
    }).catch(()=>{/* The supplied reference still works without a local index. */});
    template.oninput = () => {
      edited=true;
      sync();
      status.textContent = '';
    };
    copy.onclick = async () => {
      try {
        await navigator.clipboard.writeText(template.value);
        status.textContent = 'Copied. Review the message before sending it.';
      } catch (_) {
        template.focus();
        template.select();
        status.textContent = 'Copy the selected text into your message.';
      }
    };
  }
  function siteMap() {
    const host = document.querySelector('[data-sitemap-search]');
    if (!host || view !== 'sitemap') return;
    const input = node('input');
    input.id = 'sitemap-search';
    input.type = 'search';
    input.placeholder = 'Search pages, profiles, records and downloads';
    input.value = new URLSearchParams(location.search).get('q') || '';
    const form = node('form', null, 'reader-filters');
    form.setAttribute('role','search'); form.setAttribute('aria-label','Site map');
    const clear = node('button','Clear'); clear.type = 'reset';
    const status = node('p',null,'reader-count'); status.setAttribute('role','status');
    const hits = node('section'), other = node('ul',null,'reader-index');
    const more = node('button','More matches'); more.type = 'button';
    hits.append(node('h2','Matching people, places and records'),other,more);
    form.append(field('Find a page',input),clear);
    host.append(form,status,hits);
    const sections = [...document.querySelectorAll('.sitemap-section')].map(section => {
      const title = section.querySelector('h2').textContent;
      const items = [...section.querySelectorAll('li')].map(li => ({
        li, all:fold(title+' '+li.textContent+' '+li.querySelector('a').getAttribute('href'))
      }));
      const menu = section.querySelector('details');
      const jump = document.querySelector('.sitemap-jumps a[href="#'+section.id+'"]');
      return {section, items, menu, jump, expanded:menu.open};
    });
    const reveal = () => {
      const linked = sections.find(row => '#'+row.section.id === location.hash);
      if (linked) linked.menu.open = true;
    };
    window.addEventListener('hashchange',reveal);
    for (const {menu, jump} of sections) jump.addEventListener('click',()=>{menu.open=true;});
    let count = 0, limit = 24, searching = false;
    const summary = () => count.toLocaleString()+' navigation link'+(count === 1 ? '' : 's');
    const kinds = ['person','place','study','source','record','citation','event','finding','page'];
    const present = new Set([...document.querySelectorAll('.sitemap-section a')].map(a => a.getAttribute('href')));
    const client = searchClient(({total,matches,partial}) => {
      const distinct = new Map();
      for (const row of matches) if (!present.has(row.u)) distinct.set(row.u, row);
      const rows = [...distinct.values()].slice(0,limit);
      other.replaceChildren(...rows.map(hit => {
        const li = node('li');
        li.append(anchor(hit.u,hit.t));
        if (hit.s) li.append(node('span',hit.s,'meta'));
        return li;
      }));
      more.hidden = total <= matches.length && rows.length >= distinct.size;
      hits.hidden = !rows.length && more.hidden;
      status.textContent = summary() + (rows.length ? ' · '+rows.length+' other matches shown' : '') +
        (partial ? ' · Some indexes are unavailable.' : '');
    },() => {status.textContent = summary()+' · Additional search is unavailable.';});
    const find = () => client.query({text:input.value.trim(), kinds, limit:limit+present.size});
    function apply(save) {
      const q = input.value.trim(), terms = fold(q).split(/\s+/).filter(Boolean);
      client.cancel(); hits.hidden = true; clear.hidden = !q; count = 0; limit = 24;
      for (const group of sections) {
        const {section,items,menu,jump} = group;
        if (!searching) group.expanded = menu.open;
        let shown = 0;
        for (const {li,all} of items) {
          li.hidden = !terms.every(term => all.includes(term));
          if (!li.hidden) shown++;
        }
        section.hidden = jump.hidden = !shown;
        menu.open = q ? Boolean(shown) : group.expanded;
        menu.querySelector('summary').textContent = 'Browse '+shown.toLocaleString()+(shown===1?' page':' pages');
        section.querySelector('h2 span').textContent = '('+shown.toLocaleString()+')';
        count += shown;
      }
      searching = Boolean(q);
      status.textContent = summary();
      if (q) find();
      if (save) saveQuery({q});
    }
    input.oninput = () => apply(true);
    form.onsubmit = e => {e.preventDefault();apply(true);};
    form.onreset = e => {e.preventDefault();input.value = '';apply(true);input.focus();};
    more.onclick = () => {limit += 24;find();};
    reveal();
    apply(false);
  }
  function homeTree() {
    const preview=document.querySelector('.home-preview');
    const guide=document.querySelector('.reader-start');
    const sun=preview?.querySelector('.home-sun-link');
    const caption=preview?.querySelector('figcaption');
    const key=preview?.querySelector('.home-region-key');
    if (!guide||!sun||!caption||!key) return;
    // Preserve the illustrated descendant example in the reading guide. Without
    // scripts it remains in the same figure as the family preview.
    const example=node('figure',null,'home-sun-example');
    example.append(sun,caption);guide.append(example);
    const legend=node('figcaption');
    key.setAttribute('role','navigation');key.setAttribute('aria-label','Explore family trees by region');
    legend.append(key);preview.append(legend);
    preview.classList.add('atlas-preview');
  }
  function locators() {
    for (const svg of document.querySelectorAll('svg.home-priority-map,.place-locator:not(.study-locator) svg.place-map')) {
      const initial = svg.getAttribute('viewBox').split(/\s+/).map(Number);
      let [x,y,w,h] = initial, dragging;
      const marker=svg.querySelector('.place-boundary')&&svg.querySelector('circle');
      const relativeRadius=marker?Number(marker.getAttribute('r'))/w:0;
      const minimum=marker?Math.min(1,w/32):1;
      const bar = node('div', null, 'locator-tools');
      bar.setAttribute('role','group');
      bar.setAttribute('aria-label','Map controls');
      function apply() {
        x = Math.max(0,Math.min(960-w,x));
        y = Math.max(0,Math.min(480-h,y));
        svg.setAttribute('viewBox',[x,y,w,h].join(' '));
        if(marker)marker.setAttribute('r',relativeRadius*w);
        buttons.get('+').disabled = w <= minimum;
        buttons.get('−').disabled = w >= 960;
      }
      const zoom = z => {
        const next = Math.min(960,Math.max(minimum,w*z));
        x += (w-next)/2;
        y += (h-h*next/w)/2;
        h *= next/w; w = next;
        apply();
      };
      const buttons = new Map();
      for (const [caption,label,fn] of [['+', 'Zoom in', () => zoom(.5)], ['−','Zoom out', () => zoom(2)],
        ['Fit','Fit all places', () => {[x,y,w,h]=initial; apply();}]]) {
        const b = node('button', caption);
        b.type = 'button'; b.setAttribute('aria-label',label); b.title=label; b.onclick=fn;
        buttons.set(caption,b); bar.append(b);
      }
      svg.before(bar);
      svg.setAttribute('tabindex','0');
      svg.setAttribute('aria-label',svg.getAttribute('aria-label')+' Use the arrow keys to pan, plus and minus to zoom, and zero to fit.');
      svg.addEventListener('keydown',event => {
        const key = event.key;
        if (key==='ArrowDown') y+=h/5;
        else if (key==='ArrowUp') y-=h/5;
        else if (key==='ArrowRight') x+=w/5;
        else if (key==='ArrowLeft') x-=w/5;
        else if (key==='+' || key==='=') zoom(.5);
        else if (key==='-') zoom(2);
        else if (key==='0') [x,y,w,h]=initial;
        else return;
        event.preventDefault(); apply();
      });
      svg.onpointerdown = e => {
        if (!e.isPrimary || e.button!==0) return;
        dragging = [e.clientX,e.clientY,x,y];svg.setPointerCapture(e.pointerId);
      };
      svg.onpointermove = e => {
        if (!dragging || !e.isPrimary) return;
        const bounds = svg.getBoundingClientRect();
        x = dragging[2] + (dragging[0]-e.clientX)*w/bounds.width;
        y = dragging[3] + (dragging[1]-e.clientY)*h/bounds.height;
        apply();
      };
      svg.onlostpointercapture = svg.onpointercancel = svg.onpointerup = () => {dragging=null;};
      apply();
    }
  }
  function studySearch(list, key, rows = null) {
    if(!list)return;
    const [label,hint]={
      members:['Find a person in this study','Name, dates or public ID'],
      dates:['Find a dated event','Year, name, event or place'],
      locations:['Find a place in this study','Place name']
    }[key];
    const items=rows||[...list.children];
    const link=(url,text)=>url?anchor(root+url,text):text;
    function render(row){
      const li=node('li');
      if(key==='dates'){
        const [date,url,title,links]=row;
        li.append(date+' · ',link(url,title));
        links.forEach(([href,name],i)=>li.append(i?', ':' · ',link(href,name)));
      }else{
        const [url,name,count]=row;
        li.append(link(url,name),' ',node('span',count.toLocaleString(),'count'));
      }
      return li;
    }
    if(items.length<2){
      if(rows)list.replaceChildren(...rows.map(render));
      return;
    }
    const query=new URLSearchParams(location.search);
    const form=node('form',null,'study-search'),input=node('input');
    input.type='search';input.value=query.get(key)||'';input.placeholder=hint;
    const clear=node('button','Clear'),status=node('p',null,'meta');
    clear.type='reset';status.setAttribute('role','status');
    form.setAttribute('role','search');form.setAttribute('aria-label',label);
    form.append(field(label,input),clear,status);
    list.before(form);
    const more=node('button','Show more');
    more.type='button';more.hidden=true;
    if(rows)list.after(more);
    const index=items.map(item=>fold(!rows?item.textContent+' '+(item.dataset.studyProfile||''):
      key==='dates'?[item[0],item[2],...item[3].map(pair=>pair[1])].join(' '):item[1]));
    let limit=60;
    function filter(save){
      const terms=fold(input.value).split(/\s+/).filter(Boolean);
      const matches=items.filter((item,i)=>{
        const match=terms.every(t=>index[i].includes(t));
        if(!rows)item.hidden=!match;
        return match;
      });
      if(rows)list.replaceChildren(...matches.slice(0,limit).map(render));
      more.hidden=!rows||matches.length<=limit;
      clear.hidden=!terms.length;
      status.hidden=clear.hidden&&more.hidden;
      const shown=more.hidden?matches.length:limit;
      status.textContent=more.hidden?matches.length.toLocaleString()+' of '+items.length.toLocaleString()+' shown':
        shown.toLocaleString()+' of '+matches.length.toLocaleString()+' matches shown';
      if(save)saveQuery({[key]:input.value});
    }
    input.oninput=()=>{limit=60;filter(true);};
    more.onclick=()=>{
      const first=list.childElementCount;
      limit+=60;filter(false);
      list.children[first]?.querySelector('a')?.focus();
    };
    form.onreset=e=>{e.preventDefault();input.value='';input.oninput();input.focus();};
    form.onsubmit=e=>e.preventDefault();
    if(input.value)form.closest('details')?.setAttribute('open','');
    filter(false);
  }
  function studyRecords(details, key){
    if(!details)return;
    const fallback=details.querySelector('[data-history]');
    if(!fallback){studySearch(details.querySelector('.record-list'),key);return;}
    async function load(){
      if(!details.open||fallback.hasAttribute('aria-busy'))return;
      fallback.setAttribute('aria-busy','true');
      try{
        const data=await loadScript(fallback.dataset.history,'GENEALOGY_STUDY_HISTORY',
          value=>Array.isArray(value?.timeline)&&Array.isArray(value?.locations));
        const list=node(key==='dates'?'ol':'ul',null,'record-list');
        fallback.before(list);
        studySearch(list,key,key==='dates'?data.timeline:data.locations);
        fallback.remove();
        details.removeEventListener('toggle',load);
      }catch(_){fallback.removeAttribute('aria-busy');}
    }
    details.addEventListener('toggle',load);
    if(new URLSearchParams(location.search).get(key))details.open=true;
    load();
  }
  function studyContents() {
    if (view!=='study') return;
    const main=document.getElementById('main-content');
    const stats=main?.querySelector('.study-stats');
    if(!stats)return;
    studySearch(main.querySelector('[data-study-profile]')?.parentElement,'members');
    studyRecords(main.querySelector('#study-timeline'),'dates');
    studyRecords(main.querySelector('#study-locations'),'locations');
    const headings=[...main.querySelectorAll('h2,.study-body :is(h3,h4,h5,h6)')];
    if(headings.length<2)return;
    const layout=node('div',null,'study-reading');
    const nav=node('nav',null,'study-contents'),details=node('details'),list=node('ol');
    nav.setAttribute('aria-label','Study contents');
    details.open=!window.matchMedia?.('(max-width: 760px)').matches;
    details.append(node('summary','On this page'),list);nav.append(details);
    for(const [i,h] of headings.entries()){
      if(!h.id)h.id='study-heading-'+(i+1);
      const li=node('li',null,h.tagName!=='H2'?'study-subheading':'');
      const section=h.parentElement.matches('#study-clusters,#study-ladder,#study-gaps')?h.parentElement.id:h.id;
      li.append(anchor('#'+section,h.textContent.trim()));
      list.append(li);
    }
    const sections=headings.filter(h=>h.closest('.study-body'));
    const tier=sections.map(h=>h.tagName).sort()[0];
    const contents=sections.filter(h=>h.tagName===tier);
    const county=main.querySelector('.county-introduction');
    if(county){
      const chapters=node('ol',null,'county-chapters');
      for(const h of contents.slice(0,12)){
        const item=node('li');
        item.append(anchor('#'+h.id,h.textContent.trim()));
        chapters.append(item);
      }
      if(chapters.childElementCount)county.querySelector('.study-meta').before(chapters);
    }
    const reading=node('div',null,'study-reading-text');
    // The opening map and research question share the full width of a
    // geographic study. Start the chapter sidebar below that introduction.
    const introduction=main.querySelector(':scope > :is(#county-study,#place-study) ~ .study-header');
    const start=introduction||stats;
    while(start.nextSibling)reading.append(start.nextSibling);
    layout.append(nav,reading);
    start.after(layout);
    // Older reading links used a bare topic or a topic with underscores.
    function revealHeading(hash){
      if(!hash)return;
      let fragment;
      try {fragment=decodeURIComponent(hash.slice(1));}catch(_){return;}
      const key=fragment.toLowerCase().replace(/[^\p{L}\p{N}]+/gu,'-').replace(/^-|-$/g,'');
      const aliases={'study-hero':'.study-opening','study-story':'.study-body','study-question':'.study-question',
        'study-families':'.study-groups,.study-links','county-sources':'.study-links','study-map':'.study-locator'};
      const target=(key==='study-families' && main.querySelector('.study-origin:not([hidden])')) ||
        document.getElementById(fragment)||document.getElementById('study-body-section-'+key)||
        (key.startsWith('chapter-')&&(document.getElementById('study-body-section-'+key.slice(8))||
          (/^chapter-\d+$/.test(key)&&contents[Number(key.slice(8))])))||
        (Object.hasOwn(aliases,key)&&main.querySelector(aliases[key]));
      if(target&&main.contains(target)){
        for (let el=target;el&&el!==main;el=el.parentElement) {
          if (el.matches('details')) el.open=true;
        }
        target.scrollIntoView({block:'start'});
      }
    }
    // Open the disclosure before native anchor navigation, including when
    // the reader has closed the section and clicks the same link again.
    main.addEventListener('click',event=>{
      const link=event.target.closest('a[href^="#"]');
      if(!link||event.defaultPrevented||event.button||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
      if(!link.target&&!link.hasAttribute('download'))revealHeading(link.hash);
    });
    revealHeading(location.hash);
    window.addEventListener('hashchange',()=>revealHeading(location.hash));
  }
  function textActions(reading, label, filename, type='text/plain'){
    const actions=node('div',null,'reader-links');
    const copy=node('button','Copy '+label),file=node('button','Download '+label),status=node('span');
    copy.type=file.type='button';status.setAttribute('role','status');
    copy.onclick=async()=>{
      try{
        await navigator.clipboard.writeText(reading.value);
        status.textContent=label[0].toUpperCase()+label.slice(1)+' copied.';
      }catch(_){
        reading.select();
        status.textContent='Copy the selected '+label+' with your keyboard.';
      }
    };
    file.onclick=()=>download(filename,reading.value,type+';charset=utf-8');
    actions.append(copy,file,status);
    return actions;
  }
  function biographyComparison(details,data) {
    const label=node('label',null,'profile-diff-controls'),only=node('input');
    only.type='checkbox';only.className='profile-diff-changes-only';
    label.append(only,' Show changes only');
    const status=node('span',null,'meta');
    status.setAttribute('role','status');
    const scroll=node('div',null,'profile-diff-scroll');
    scroll.tabIndex=0;
    scroll.setAttribute('role','region');
    scroll.setAttribute('aria-label','Biography comparison');
    const table=node('table',null,'profile-update-diff');
    const header=table.createTHead().insertRow();
    for (const title of ['Captured biography','Suggested biography']) {
      const th=node('th',title);th.scope='col';header.append(th);
    }
    const rows=table.createTBody();
    // Match str.splitlines in the edition builder, including CRLF source copies.
    const lines=value=>value.split(/\r\n|[\n\v\f\r\x1c-\x1e\x85\u2028\u2029]/);
    const before=lines(data.snapshot.text),after=lines(data.biography);
    const unchanged=[];
    let count=0;
    function cell(row,source,i,end,marker) {
      const td=row.insertCell();
      if(i>=end){td.setAttribute('aria-label','No corresponding line');return;}
      const number=node('span',marker+(i+1),'profile-diff-line-number');
      td.append(number,node('span',source[i],'profile-diff-text'));
    }
    function update() {
      for(const row of unchanged)row.hidden=only.checked;
      status.textContent=(only.checked?count-unchanged.length:count)+' of '+count+' rows shown';
    }
    function render() {
      if(!details.open)return;
      details.removeEventListener('toggle',render);
      for(const [kind,a,b,c,d] of data.alignment) {
        for(let i=0;i<Math.max(b-a,d-c);i++) {
          const row=rows.insertRow(),same=kind==='equal';
          if(same)unchanged.push(row);
          else row.className='profile-diff-change';
          cell(row,before,a+i,b,same?'':'−');
          cell(row,after,c+i,d,same?'':'+');
          count++;
        }
      }
      update();
    }
    only.onchange=update;
    scroll.append(table);
    details.append(label,status,scroll);
    details.addEventListener('toggle',render);
  }
  function studyEditions(){
    for(const area of document.querySelectorAll('details[data-edition]')){
      async function load(){
        if(!area.open||area.hasAttribute('aria-busy'))return;
        area.setAttribute('aria-busy','true');
        const key=area.dataset.edition;
        const error=area.querySelector('.edition-error');
        try{
          const data=await loadScript('data/studies/'+key,'GENEALOGY_EDITION_'+key,
            value=>typeof value?.draft==='string');
          const columns=node('div',null,'edition-columns');
          const profile=area.classList.contains('profile-update-disclosure')&&typeof data.biography==='string';
          function panel(title,value,label,filename,type){
            const block=node(profile?'details':'div'),reading=node('textarea');
            reading.readOnly=true;reading.rows=profile?28:15;reading.value=value;
            if(profile){
              reading.className='profile-draft';
              reading.setAttribute('aria-label',title);
              block.open=true;
              block.append(node('summary',title),reading);
            }else block.append(field(title,reading));
            block.append(textActions(reading,label,filename,type));
            columns.append(block);
          }
          if(data.snapshot){
            const {date,label,text}=data.snapshot;
            const caption=profile?'Captured biography':'Earlier publication';
            panel(caption+' · '+label+(date?' · accessed '+date:''),text,
              'earlier text','earlier-publication.txt');
          }
          if(profile){
            if(data.snapshot){
              const source=anchor('../'+data.snapshot.url,'Read the captured biography and its citation');
              area.append(source);
            }else area.append(node('p','No earlier biography is linked to this draft.','meta'));
            panel('Suggested biography',data.biography,'suggested biography','suggested-biography.txt');
          }else panel('Current study · Markdown',data.draft,'draft','study-draft.md','text/markdown');
          for(const format of Object.values(data.formats||{})){
            panel(format.label,format.text,format.label,format.filename,'text/plain');
          }
          if(data.changes){
            const difference=node('details',null,'edition-difference');
            difference.append(node('summary',profile?'Compare the biographies line by line':'Compare the study body line by line'),
              node('p','A minus marks earlier wording. A plus marks new wording. Generated titles and source lists are excluded.','meta'));
            const raw=node('pre',data.changes);
            if(profile&&data.alignment){
              biographyComparison(difference,data);
              const text=node('details');
              text.append(node('summary','Plain text changes'),raw);
              difference.append(text);
            }else difference.append(raw);
            area.append(difference);
          }
          area.append(columns);
          area.removeEventListener('toggle',load);
          error?.remove();
        }catch(_){
          if(!error)area.append(node('p','The complete text could not be loaded. Close and reopen to try again.','edition-error'));
        }finally{area.removeAttribute('aria-busy');}
      }
      area.addEventListener('toggle',load);
      load();
    }
  }
  function changeLog() {
    if (view !== 'changes' || new URLSearchParams(location.search).get('edition') !== 'updates') return;
    // The directory address leads with current research. Older bookmarks
    // lead with the site's own release notes. Both include the full history.
    const latest = document.getElementById('latest-research');
    const releases = document.querySelector('.site-releases');
    if (!latest || !releases) return;
    latest.after(node('h2','Release history'),releases);
    const lead = document.querySelector('main > .lead');
    const findings = document.querySelector('main > .change-findings');
    if (lead && findings) {
      findings.classList.add('lead');
      lead.classList.remove('lead');
      lead.before(findings);
    }
  }

  function researchExtract() {
    const target = document.querySelector('[data-research-extract]');
    if (!target) return;
    const area = node('details',null,'research-extract');
    area.append(node('summary','Copy research notes and source links'));
    const reading = node('textarea');
    reading.readOnly=true;
    reading.rows=12;
    const actions=textActions(reading,'notes','research-notes.txt');
    function populate() {
      if (reading.value) return;
      const blocks = document.querySelectorAll('main h1,main h2,main h3,main p,main li,main tr');
      const parts=[];
      for (const block of blocks) {
        if (block.closest('nav,.research-extract,.back-link,.reader-links,.note-controls,.study-edition,.study-search') ||
            block.querySelector('p,li,tr,h2,h3')) continue;
        const value = block.textContent.replace(/\s+/g,' ').trim();
        if (!value) continue;
        const links = [...block.querySelectorAll('a[href]')].map(a=>a.getAttribute('href'));
        parts.push([value,...links].join('\n'));
      }
      reading.value=parts.join('\n\n')+'\n';
    }
    // Native toggle events are queued. Populate before the first click or
    // keyboard activation can expose an empty copy field.
    area.querySelector('summary').addEventListener('click',populate);
    area.addEventListener('toggle',()=>{ if (area.open) populate(); });
    area.append(field('Public text on this page and links relative to it',reading),actions);
    target.append(area);
  }
  if (document.body.hasAttribute('data-portable')) return;
  rail();
  selectedPerson();
  studyContents();
  studyEditions();
  changeLog();
  researchExtract();
  homeTree();
  locators();
  groupOverview();
  biography();
  corrections();
  siteMap();
})();

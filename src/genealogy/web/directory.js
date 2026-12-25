/* Search the complete public collection even when the HTML is split across pages. */
(() => {
  'use strict';
  const box = document.querySelector('[data-directory]');
  const data = window.GENEALOGY_DIRECTORY;
  if (!box || !data?.rows?.length) return;
  const {node, anchor, fold, download, storage, saveQuery, pager, field, select} = window.GenealogyReader;
  const results = box.querySelector('.reader-list');
  const summary = node('p', '', 'reader-count');
  summary.setAttribute('role', 'status');
  const controls = node('form', '', 'reader-filters');
  controls.setAttribute('role', 'search');
  controls.setAttribute('aria-label', 'Filter this collection');
  const view=box.dataset.directory;
  const fields = new Map();
  function add(key, label, input) {
    input.name = key;
    fields.set(key, input);
    controls.append(field(label, input));
    return input;
  }
  const search = add('q', 'Search', node('input'));
  search.type = 'search';
  search.placeholder = 'Name, place or words';
  for (const [key, label] of Object.entries(data.facets)) {
    const unique = [...new Set(data.rows.map(r => r.tags?.[key]).filter(Boolean))];
    unique.sort((a,b) => a.localeCompare(b, undefined, {numeric: true}));
    add(key, label, select([['', 'All'], ...unique.map(v => [v, v])]));
  }
  if (data.years) {
    for (const [key, label] of [['from', 'From year'], ['to', 'To year']]) {
      const input = add(key, label, node('input'));
      input.type = 'number';
      input.min = '1';
      input.max = '9999';
    }
  }
  const scored = data.rows.some(r => Number.isFinite(r.estimate));
  if (scored) {
    const input = add('minimum', 'Minimum estimate (%)', node('input'));
    input.type = 'number'; input.min = '1'; input.max = '99';
  }
  const orderLabel=view==='notables'?'Featured biographies':view==='library'?'Featured studies':'Collection order';
  if (view==='library') add('display','Show',select([['','Collections'],['list','List']]));
  add('order', 'Order', select([['', orderLabel], ['title', 'A–Z'], ['reverse', 'Z–A'],
    ...(scored ? [['estimate', 'Highest estimate']] : []),
    ...(data.years ? [['year', 'Earliest first'], ['newest', 'Latest first']] : [])]));
  if (data.review) add('draft', 'Local decision', select([
    ['', 'All items'], ['staged', 'Staged in this browser'], ['pending', 'Still to review']
  ]));
  const reset = node('button', 'Reset');
  reset.type = 'reset';
  controls.append(reset);
  const exportRows = node('button', box.dataset.directory === 'source-copies' ?
    'Download enquiry list' : 'Export matching entries');
  exportRows.type = 'button';
  if (!data.review) controls.append(exportRows);
  const nav = pager('Result pages', next => {page = next; render(true); summary.focus();});
  summary.tabIndex = -1;
  const params = new URLSearchParams(location.search);
  if (view==='early-records'&&/^\d{1,4}-\d{1,4}$/.test(params.get('era'))) {
    const [first,last]=params.get('era').split('-');
    if (!params.has('from')&&+first) params.set('from',first);
    if (!params.has('to')) params.set('to',last);
    params.delete('era');
  }
  if (view==='library'&&params.has('category')&&!params.has('kind')) params.set('kind',params.get('category'));
  if (params.get('sort')==='name'&&!params.has('order')) params.set('order','title');
  for (const [key, input] of fields) {
    if (params.has(key)) input.value = params.get(key);
    if (input.tagName === 'SELECT' && input.selectedIndex < 0) input.selectedIndex = 0;
  }
  let page = Math.max(0, (Number.parseInt(params.get('page'), 10) || 1) - 1);
  const rows = data.rows.map(entry => ({...entry, search: fold([entry.title, entry.detail, entry.year,
    ...Object.values(entry.tags || {}), entry.terms, ...(entry.links || []).map(l => l[1])].join(' '))}));

  // Private annotations are local to this published site, separate from the research database.
  const drafts = new Map();
  const draftKey = 'decisions';
  const stageBar = node('div', '', 'review-actions');
  const info = node('span');
  info.setAttribute('role', 'status');
  const exportButton = node('button', 'Export staged decisions');
  exportButton.type = 'button';
  function updateStage(message = '') {
    exportButton.disabled = drafts.size === 0;
    info.textContent = `${drafts.size} staged decision${drafts.size === 1 ? '' : 's'}. ${message}`;
  }
  function persist() {
    const written = storage.set(draftKey, Object.fromEntries(drafts));
    updateStage(written ? 'Saved in this browser.' : 'Browser storage is unavailable. Export before leaving.');
  }
  if (data.review) {
    const saved = storage.get(draftKey, {});
    for (const row of rows) {
      const value = saved?.[row.key];
      if (value && typeof value.summary === 'string' && typeof value.source === 'string') drafts.set(row.key, value);
    }
    exportButton.addEventListener('click', () => {
      const decisions = rows.filter(r => drafts.has(r.key)).map(r => {
        const {summary, source, confidence, next} = drafts.get(r.key);
        return {review_item: r.key, record_id: r.record_id, title: r.title, url: r.url, kind: r.tags.kind,
                current_status: r.tags.status, summary, source, confidence, next};
      });
      download('staged-decisions.json', JSON.stringify(decisions, null, 2) + '\n');
    });
    stageBar.append(info, exportButton);
    updateStage();
    box.before(stageBar);
  }
  function editor(row) {
    const details = node('details', '', 'review-editor');
    const legend = node('summary');
    const form = node('form');
    const inputs = {};
    for (const [key, label, required] of [['summary', 'Decision summary', true], ['source', 'Source and locator', true],
                                         ['confidence', 'Confidence', true], ['next', 'Next check', false]]) {
      const input = key === 'confidence' ? select([['', 'Choose an assessment'], ...[
        'Documented', 'Probable', 'Possible', 'Disproved', 'Unassessed'
      ].map(v => [v, v])]) : node('textarea');
      input.required = required;
      input.name = key;
      if (input.tagName === 'TEXTAREA') {input.maxLength = 4000; input.rows = 3;}
      input.addEventListener('input', () => input.setCustomValidity(''));
      inputs[key] = input;
      form.append(field(label, input));
    }
    const preview = node('output', '', 'decision-preview');
    const updateDraft = () => {
      preview.hidden = !inputs.summary.value.trim();
      preview.textContent = [row.title, inputs.summary.value.trim(), inputs.source.value.trim(),
        inputs.confidence.value, inputs.next.value.trim()].filter(Boolean).join('\n');
    };
    form.addEventListener('input', updateDraft);
    const submit = node('button', 'Stage decision');
    const remove = node('button', 'Remove decision');
    remove.type = 'button';
    function fill() {
      const value = drafts.get(row.key);
      legend.textContent = value ? 'Staged locally · edit decision' : 'Stage a sourced decision';
      for (const [key, input] of Object.entries(inputs)) input.value = value?.[key] || '';
      remove.hidden = !value;
      updateDraft();
    }
    form.addEventListener('submit', event => {
      event.preventDefault();
      for (const input of Object.values(inputs)) {
        if (input.required && !input.value.trim()) {
          input.setCustomValidity('Enter a value.'); input.reportValidity(); return;
        }
      }
      drafts.set(row.key, Object.fromEntries(Object.entries(inputs).map(([k,v]) => [k, v.value.trim()])));
      persist(); fill(); details.open = false;
      if (fields.get('draft').value === 'pending') { render(false); summary.focus(); }
      else legend.focus();
    });
    remove.addEventListener('click', () => {
      drafts.delete(row.key); persist(); fill(); details.open = false;
      if (fields.get('draft').value === 'staged') { render(false); summary.focus(); }
      else legend.focus();
    });
    form.append(preview, submit, remove);
    details.append(legend, form);
    fill();
    return details;
  }
  const viewer = document.querySelector('[data-document-viewer]');
  function preview(row, trigger) {
    const caption = node('h2', row.title);
    const controls = node('div', '', 'reader-filters');
    const viewport = node('div', '', 'document-viewport');
    const img = node('img');
    img.src = row.url;
    img.alt = row.title;
    img.onerror = () => viewport.replaceChildren(node('p', 'Unable to display this image. Try opening the file.'));
    viewport.tabIndex = 0;
    viewport.setAttribute('role', 'region');
    viewport.setAttribute('aria-label', row.title);
    let zoom = 1;
    const resize = z => {
      zoom = Math.max(1, Math.min(z, 5));
      img.style.width = (zoom * 100) + '%';
      minus.disabled = zoom === 1;
      plus.disabled = zoom === 5;
    };
    const minus = node('button', 'Zoom out'), plus = node('button', 'Zoom in');
    const reset = node('button', 'Fit width'), close = node('button', 'Close preview');
    minus.onclick = () => resize(zoom - 0.5);
    plus.onclick = () => resize(zoom + 0.5);
    reset.onclick = () => resize(1);
    close.onclick = () => {viewer.replaceChildren(); trigger.focus();};
    resize(1);
    controls.append(minus, plus, reset, anchor(row.url, 'Open original'), close);
    viewport.append(img);
    viewer.replaceChildren(caption, controls, viewport);
    close.focus();
    viewer.scrollIntoView({block: 'start'});
  }
  function item(row,level=2) {
    const li = node('li');
    const year=view==='notables'&&row.year?'Born '+row.year:row.year;
    const tags = [year, ...Object.values(row.tags || {})].filter(Boolean);
    if (tags.length) li.append(node('p', tags.join(' · '), 'eyebrow'));
    const title = node('h'+level);
    title.append(anchor(row.url, row.title));
    li.append(title);
    if (row.detail) li.append(node('p', row.detail));
    if (row.links?.length) {
      const related = node('p', '', 'meta');
      row.links.forEach(([url, label], i) => {
        if (i) related.append(' · ');
        related.append(anchor(url, label));
      });
      li.append(related);
    }
    if (data.review) li.append(editor(row));
    if (viewer && row.tags.kind === 'Image') {
      const button = node('button', 'Preview image');
      button.setAttribute('aria-label', 'Preview image · ' + row.title);
      button.onclick = () => preview(row, button);
      li.append(button);
    }
    return li;
  }
  function render(save) {
    const query = Object.fromEntries([...fields].map(([k,v]) => [k, v.value.trim()]));
    const terms = fold(query.q).split(/\s+/).filter(Boolean);
    const active = Object.keys(data.facets).filter(k => query[k]);
    const found = rows.filter(r => terms.every(t => r.search.includes(t)) &&
      active.every(k => r.tags?.[k] === query[k]) &&
      (!query.draft || drafts.has(r.key) === (query.draft === 'staged')) &&
      (!query.minimum || (Number.isFinite(r.estimate) && r.estimate >= +query.minimum)) &&
      (!(query.from || query.to) || (r.year != null && (!query.from || r.year >= +query.from) && (!query.to || r.year <= +query.to))));
    if (['title','reverse'].includes(query.order)) {
      found.sort((a,b) => a.title.localeCompare(b.title) * (query.order === 'reverse' ? -1 : 1));
    } else if (query.order === 'estimate') {
      found.sort((a,b) => (b.estimate||0)-(a.estimate||0));
    } else if (query.order) {
      found.sort((a,b) => (!a.year - !b.year) || (a.year - b.year) * (query.order === 'newest' ? -1 : 1));
    }
    exportRows.disabled = found.length === 0;
    exportRows.onclick = () => {
      const entries = found.map(({title, detail, tags, year, url, links, estimate}) =>
        ({title, detail, tags, year, estimate, url, links}));
      download(box.dataset.directory + '.json', JSON.stringify(entries, null, 2) + '\n');
    };
    const count = Math.ceil(found.length / data.size);
    page = Math.min(page, Math.max(0, count - 1));
    const batch = found.slice(page * data.size, (page + 1) * data.size);
    viewer?.replaceChildren();
    results.classList.toggle('study-cards',view==='library'&&query.display!=='list');
    const group=view==='notables'?'connection':view==='early-records'?'era':view==='library'&&query.display!=='list'?'kind':'';
    if (group&&!query.order) {
      const parts=new Map();
      for (const entry of batch) {
        const label=entry.tags?.[group]||'';
        if (!parts.has(label)) parts.set(label,[]);
        parts.get(label).push(entry);
      }
      results.replaceChildren(...[...parts].flatMap(([label,entries])=>{
        if (!label) return entries.map(item);
        const chunk=node('li',null,'directory-section');
        const heading=node('h2',label);
        const list=node('ol',null,'reader-list');list.setAttribute('role','list');
        list.append(...entries.map(e=>item(e,3)));
        chunk.append(heading,list);
        return [chunk];
      }));
    } else results.replaceChildren(...batch.map(entry=>item(entry)));
    summary.textContent = found.length ? `${found.length.toLocaleString()} of ${rows.length.toLocaleString()} entries` :
      query.from && query.to && +query.from > +query.to ? 'The start year is later than the end year.' : 'No entries match these filters.';
    nav.update(page, count);
    if (save) saveQuery({...query, ...(view==='library'?{category:''}:{}),
      ...(['library','notables'].includes(view)?{sort:''}:{}), page: page ? page + 1 : ''});
  }
  controls.addEventListener('submit', e => e.preventDefault());
  fields.forEach(input => input.addEventListener(input.tagName === 'SELECT' ? 'change' : 'input', () => {
    page = 0; render(true);
  }));
  controls.addEventListener('reset', e => {
    e.preventDefault();
    fields.forEach(input => {input.value = '';});
    page = 0; render(true); search.focus();
  });
  box.querySelector('.reader-pager')?.remove();
  box.prepend(controls, summary);
  box.append(nav.element);
  render(false);
})();

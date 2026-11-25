import { esc, fmt, money, safeLink } from './format.js';

const names = {
  'ranked-programs-and-deals': 'Ranked programs and deals',
  'ranked-live-findings': 'Project findings and sources',
  'ranked-country-sector-coverage': 'Spending coverage by sector',
  'country-sector-spending': 'Verified profile spending by sector',
  'catalogue-search-trail': 'Catalogue search trail',
  'exim-country-sector-disbursed-or-shipped': 'EXIM shipments or disbursements by sector',
};
const priority = Object.keys(names);
const pageSize = 20;
const label = (name) => names[name] ?? name.replace(/[-_]/g, ' ').replace(/^./, (c) => c.toUpperCase());
const field = (table, name) => table.columns.indexOf(name);
const isAmount = (name) => /subtotal_usd$|net_disbursements_usd$|^fy26_q3_disbursed_or_shipped_usd$/.test(name);
const countBy = (rows, index) => {
  const counts = new Map();
  for (const row of rows) {
    const key = row[index] || 'Unclassified';
    counts.set(key, (counts.get(key) ?? 0) + 1);
  }
  return [...counts];
};

function bars(title, entries, format = fmt.format) {
  const displayed = [...entries].sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])).slice(0, 8);
  if (!displayed.length) return '';
  const scale = Math.max(1, ...displayed.map(([, value]) => Math.abs(value)));
  return `<figure class="research-figure"><figcaption>${esc(title)}</figcaption>
    <ul>${displayed.map(([name, value]) => `<li><span>${esc(name)}</span>
      <span class="research-value">${esc(format(value))}</span>
      <span class="research-track" aria-hidden="true"><i class="${value < 0 ? 'negative' : ''}" style="width:${100 * Math.abs(value) / scale}%"></i></span>
    </li>`).join('')}</ul></figure>`;
}

export function mountProgramResearch(root, tables, country) {
  if (!tables) return;
  const keys = [...priority.filter((key) => tables[key]), ...Object.keys(tables).filter((key) => !priority.includes(key))];
  root.innerHTML = `<section class="panel research-panel"><h3>Program research</h3>
    <div class="research-controls">
      <label>Scope<select data-research="scope"><option value="country">${esc(country.name)}</option><option value="all">All countries</option></select></label>
      <label>Dataset<select data-research="dataset">${keys.map((key) => `<option value="${esc(key)}">${esc(label(key))}</option>`).join('')}</select></label>
      <label>Search records<input type="search" data-research="query" placeholder="Project, sector, identifier or finding"></label>
      <label>Sector<select data-research="sector"><option value="">All sectors</option></select></label>
    </div>
    <div data-research="charts" class="research-charts"></div>
    <p class="hint">Funding measures retain their source definitions. A blank amount means unreported. EXIM reports a combined shipment or disbursement measure.</p>
    <p data-research="status" role="status"></p>
    <div data-research="results"></div>
    <div class="pager"><button class="smallbtn" data-research="prev">Previous</button><button class="smallbtn" data-research="next">Next</button></div>
  </section>`;
  const control = (name) => root.querySelector(`[data-research="${name}"]`);
  const ranked = tables['ranked-programs-and-deals'];
  const projectFields = new Map(ranked.rows.map((row) => [row[field(ranked, 'project_key')], row]));
  let page = 0;

  function render(resetSector = false) {
    const table = tables[control('dataset').value];
    const countryIndex = field(table, 'iso3');
    const nameIndex = field(table, 'country');
    const projectIndex = field(table, 'project_key');
    const rankedRow = (row) => projectFields.get(row[projectIndex]);
    const sectorIndex = ['sector', 'reported_sector'].map((name) => field(table, name)).find((index) => index >= 0);
    const sector = (row) => row[field(table, 'verified_sector')] || row[sectorIndex] || rankedRow(row)?.[field(ranked, 'reported_sector')] || '';
    const scoped = table.rows.filter((row) => {
      if (control('scope').value === 'all') return true;
      if (countryIndex >= 0) return row[countryIndex] === country.iso3;
      if (nameIndex >= 0) return row[nameIndex] === country.name;
      if (projectIndex >= 0) return rankedRow(row)?.[field(ranked, 'iso3')] === country.iso3;
      return true;
    });
    if (resetSector) {
      const sectors = [...new Set(scoped.map(sector).filter(Boolean))].sort((a, b) => a.localeCompare(b));
      control('sector').innerHTML = '<option value="">All sectors</option>' +
        sectors.map((value) => `<option>${esc(value)}</option>`).join('');
      control('sector').disabled = !sectors.length;
    }
    const terms = control('query').value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const selectedSector = control('sector').value;
    const rows = scoped.filter((row) => {
      if (selectedSector && sector(row) !== selectedSector) return false;
      const haystack = [...row, sector(row), rankedRow(row)?.[field(ranked, 'title')]].join(' ').toLowerCase();
      return terms.every((term) => haystack.includes(term));
    });
    const type = ['evidence_type', 'live_review', 'source_id'].map((name) => field(table, name)).find((index) => index >= 0);
    const amount = table.columns.findIndex(isAmount);
    const displayName = field(table, 'title');
    const charts = [
      rows.some(sector) ? bars('Records by sector · up to 8', countBy(rows.map((row) => [sector(row)]), 0)) : '',
      type === undefined ? '' : bars(`${label(table.columns[type])} · up to 8`, countBy(rows, type)),
      amount < 0 ? '' : bars(`${label(table.columns[amount])} · up to 8 rows`, rows.filter((row) => row[amount] !== '' && Number.isFinite(Number(row[amount]))).map((row) => [
        [row[nameIndex] || row[countryIndex], row[displayName] || sector(row)].filter(Boolean).join(' · ') || 'Reported amount',
        Number(row[amount]),
      ]), money),
    ];
    control('charts').innerHTML = charts.join('');
    const start = page * pageSize;
    control('status').textContent = rows.length ? `${fmt.format(start + 1)}–${fmt.format(Math.min(start + pageSize, rows.length))} of ${fmt.format(rows.length)} records` : 'No records match the current filters.';
    const shown = rows.slice(start, start + pageSize);
    const cell = (value, col) => {
      const link = safeLink(value, 'Open source');
      if (link) return link;
      if (col === projectIndex && value && projectFields.has(value) && control('dataset').value !== 'ranked-live-findings') return `<button class="linkBtn" data-project-search="${esc(value)}">${esc(value)}</button>`;
      return value === '' ? '—' : esc(value);
    };
    control('results').innerHTML = shown.length ? `<div class="tablewrap" tabindex="0" role="region" aria-label="Research records">
      <table><thead><tr>${table.columns.map((name) => `<th scope="col">${esc(label(name))}</th>`).join('')}</tr></thead>
      <tbody>${shown.map((row) => `<tr>${row.map((value, index) => `<td>${cell(value, index)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>` : '';
    control('prev').disabled = page === 0;
    control('next').disabled = start + pageSize >= rows.length;
  }
  for (const key of ['scope', 'dataset', 'query', 'sector']) {
    control(key).addEventListener(key === 'query' ? 'input' : 'change', () => {
      page = 0;
      render(key === 'scope' || key === 'dataset');
    });
  }
  for (const [key, delta] of [['prev', -1], ['next', 1]]) {
    control(key).onclick = () => {
      page += delta;
      render();
    };
  }
  control('results').onclick = (event) => {
    const project = event.target.closest('[data-project-search]');
    if (!project) return;
    control('query').value = project.dataset.projectSearch;
    control('dataset').value = 'ranked-live-findings';
    page = 0;
    render(true);
    control('query').focus();
  };
  render(true);
}

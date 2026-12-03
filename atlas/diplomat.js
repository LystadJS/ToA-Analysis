import { esc, compact, money, safeLink } from './format.js';

const sum = (values) => values.reduce((total, value) => total + value, 0);
const dollars = (x) => (x == null ? 'Unreported' : compact.format(x));
const fa = 'https://foreignassistance.gov/data';
const widthObserver = new ResizeObserver(([entry]) => {
  if (entry.contentRect.width > 0)
    document.documentElement.style.setProperty(
      '--payment-chart-width',
      Math.min(720, entry.contentRect.width) + 'px',
    );
});

function observations(values, years) {
  let total = null;
  return years.map((year) => {
    const value = values[year] ?? null;
    if (value != null) total = (total ?? 0) + value;
    return { year, value, total };
  });
}

function chart(rows, bounds, year, mode, title) {
  if (!rows.some((p) => p.value != null))
    return '<p class="noSpending">Annual disbursements unavailable.</p>';
  const [lo, hi] = bounds;
  const left = 60,
    right = 596,
    top = 11,
    bottom = 140;
  const x = (i) => left + ((i + 0.5) * (right - left)) / rows.length;
  const y = (v) => bottom - ((v - lo) / (hi - lo)) * (bottom - top);
  const span = hi - lo;
  const base = 10 ** Math.floor(Math.log10(span / 3));
  const step = ([1, 2, 5, 10].find((v) => v * base >= span / 3) ?? 10) * base;
  const ticks = [0];
  for (let v = step; v <= hi; v += step) ticks.push(v);
  for (let v = -step; v >= lo; v -= step) ticks.push(v);
  const grid = ticks
    .map(
      (v) =>
        `<path d="M${left} ${y(v)}H${right}" stroke="#d5dfd9"/><text x="${left - 6}" y="${y(v) + 4}" text-anchor="end">${compact.format(v)}</text>`,
    )
    .join('');
  let line = '',
    carry = '';
  const marks = [];
  rows.forEach((p, i) => {
    if (p.total == null) return;
    if (mode !== 'annual' && i && rows[i - 1].total != null) {
      const segment = `M${x(i - 1)} ${y(rows[i - 1].total)}L${x(i)} ${y(p.total)}`;
      if (p.value == null || rows[i - 1].value == null) carry += segment;
      else line += segment;
    }
    if (p.value == null) return;
    const cx = x(i),
      annual = y(p.value),
      cumulative = y(p.total);
    const tip = `<title>FY ${p.year} · Annual ${money(p.value)} · Cumulative ${money(p.total)}</title>`;
    if (mode !== 'cumulative')
      marks.push(
        `<rect x="${cx - 5}" y="${Math.min(annual, y(0))}" width="10" height="${Math.max(0.7, Math.abs(y(0) - annual))}" fill="#4d887b">${tip}</rect>`,
      );
    if (mode !== 'annual') {
      marks.push(`<circle cx="${cx}" cy="${cumulative}" r="2.6" fill="#243d68">${tip}</circle>`);
    }
  });
  const years = rows.map((p) => p.year);
  return `<svg class="dollarChart" viewBox="0 0 608 167" role="img" aria-label="${esc(title)} in current U.S. dollars">
    ${grid}<path d="M${x(years.indexOf(year))} ${top}V${bottom}" stroke="#87632c" stroke-dasharray="3 3"/>
    <path d="${carry}" stroke="#243d68" stroke-dasharray="3 3" fill="none"/><path d="${line}" stroke="#243d68" stroke-width="2" fill="none"/>${marks.join('')}
    ${years.map((v, i) => (i === 0 || i === years.length - 1 || (v % 5 === 0 && i < years.length - 2) ? `<text x="${x(i)}" y="160" text-anchor="middle">${v}</text>` : '')).join('')}</svg>`;
}

function stats(row, partial) {
  return `<div class="sumPair"><div><span>FY ${row.year}${partial ? ' · partial' : ''}</span><strong title="${money(row.value)}">${dollars(row.value)}</strong></div>
    <div><span>Cumulative through FY ${row.year}</span><strong title="${money(row.total)}">${dollars(row.total)}</strong></div></div>`;
}

function projectOptions(finance, findings, review, research, code, dossier, catalogue, resultValue) {
  const evidence = new Map(),
    titles = new Map(),
    observed = new Map();
  for (const key of ['ranked-programs-and-deals', 'profile-programs']) {
    const { columns, rows } = research[key];
    for (const row of rows) {
      if (row[columns.indexOf('iso3')] !== code) continue;
      if (
        key === 'ranked-programs-and-deals' &&
        ['ppi', 'gates'].includes(row[columns.indexOf('source_id')])
      )
        continue;
      titles.set(
        row[columns.indexOf(key === 'profile-programs' ? 'project_id' : 'project_key')],
        row[columns.indexOf('title')],
      );
    }
  }
  function add(key, note) {
    if (!evidence.has(key)) evidence.set(key, []);
    evidence.get(key).push(note);
  }
  for (const r of review.reports)
    add(r.project_key, {
      label:
        r.eligibility === 'Related published evaluation'
          ? r.title + ' · donor or host role unconfirmed'
          : r.title,
      text: r.summary,
      scope: r.limitation,
      url: r.url,
      study: true,
    });
  for (const [list, study] of [
    [findings.studies, true],
    [findings.reported, false],
  ]) {
    for (const r of list)
      add(r.project_key || r.project_id, {
        label: r.evidence_type,
        text: r.finding,
        scope: r.scope,
        url: r.url,
        study,
      });
  }
  const programs = new Map(dossier.program.filter((p) => p.provider === 'USA').map((p) => [p.id, p]));
  for (const r of dossier.result) {
    if (
      r.provider !== 'USA' ||
      !['Outcome', 'Output', 'Goal'].includes(r.level) ||
      (r.actual == null && !r.actual_text)
    )
      continue;
    const p = programs.get(r.program_id);
    if (!p) continue;
    titles.set(p.id, p.name);
    if (!observed.has(p.id)) observed.set(p.id, []);
    observed
      .get(p.id)
      .push({
        indicator: r.indicator,
        value: resultValue(r),
        year: r.observed_year,
        baseline: r.baseline ?? r.baseline_text,
        method: r.method,
        scope: r.interpretation,
        url: p.citation || catalogue.get(p.source_id)?.download_url,
      });
  }
  const linked = new Set();
  const options = finance.programs.map((p) => {
    const notes = p.keys.flatMap((k) => evidence.get(k) ?? []);
    p.keys.forEach((k) => linked.add(k));
    return {
      ...p,
      notes,
      observed: p.keys.flatMap((k) => observed.get(k) ?? []),
      paid: sum(Object.values(p.years)),
    };
  });
  for (const key of new Set([...evidence.keys(), ...observed.keys()])) {
    if (!linked.has(key) && titles.has(key))
      options.push({
        id: key,
        title: titles.get(key),
        years: {},
        notes: evidence.get(key) ?? [],
        observed: observed.get(key) ?? [],
        agency: '',
        paid: null,
      });
  }
  return options.sort(
    (a, b) =>
      (b.paid != null) - (a.paid != null) ||
      Number(b.notes.some((x) => x.study)) - Number(a.notes.some((x) => x.study)) ||
      Number(!!(b.notes.length || b.observed.length)) -
        Number(!!(a.notes.length || a.observed.length)) ||
      b.paid - a.paid ||
      a.title.localeCompare(b.title),
  );
}

export function mountDiplomat(
  finance,
  release,
  country,
  findings,
  review,
  research,
  dossier,
  catalogue,
  resultValue,
) {
  const root = document.querySelector('#diplomat');
  const years = release.years;
  const annual = observations(finance.annual, years);
  const options = projectOptions(
    finance,
    findings,
    review,
    research,
    country.iso3,
    dossier,
    catalogue,
    resultValue,
  );
  const byId = new Map(options.map((p) => [p.id, p]));
  const frequencies = new Map();
  for (const p of options) frequencies.set(p.title, (frequencies.get(p.title) ?? 0) + 1);
  const selectedYear = annual.filter((r) => r.value != null).at(-1)?.year ?? years.at(-1);
  const header = document.querySelector('#countryFacts');
  widthObserver.observe(header);
  header.innerHTML = `<div class="spendingHeading">U.S. foreign assistance</div><div id="countryStats"></div>
    <div id="countryChart"></div><div class="chartKey"><span>Annual disbursements</span><span>Cumulative disbursements</span></div>`;
  root.innerHTML = `<div class="diplomatControls">
    <label>Fiscal year <select id="fiscalYear">${years.map((y) => `<option value="${y}" ${y === selectedYear ? 'selected' : ''}>${y}${y === release.partialYear ? ' · partial' : ''}</option>`).join('')}</select></label>
    <label>Show <select id="displayMeasure"><option value="both">Annual and cumulative</option><option value="annual">Annual only</option><option value="cumulative">Cumulative only</option></select></label>
    </div><section class="programView"><h2>Programs</h2>${
      options.length
        ? `
    <div class="programPicker"><input type="search" id="programSearch" placeholder="Find a program" aria-label="Find a program">
    ${options.some((p) => p.notes.length || p.observed.length) ? '<label class="resultFilter"><input id="withResults" type="checkbox"> With results</label>' : ''}
    <select id="programPick" aria-label="Select a named program"></select></div>
    <div id="selectedProgram"></div>`
        : '<p>No named program reported.</p>'
    }</section>
    <details class="disclosure" id="dollarValues"><summary>Annual figures and sources</summary><div></div></details>`;
  const el = (id) => document.getElementById(id);
  let selected = options[0],
    magnified = false;
  function populate() {
    const term = el('programSearch').value.trim().toLowerCase();
    const resultsOnly = el('withResults')?.checked;
    const filtered = options.filter(
      (p) =>
        (!resultsOnly || p.notes.length || p.observed.length) &&
        (p.title + ' ' + p.agency + ' ' + p.id).toLowerCase().includes(term),
    );
    el('programPick').innerHTML = filtered
      .map(
        (p) =>
          `<option value="${esc(p.id)}">${esc(p.title)}${frequencies.get(p.title) > 1 ? ' · ' + esc(p.agency) + ' ' + esc(p.id) : ''}</option>`,
      )
      .join('');
    if (!filtered.includes(selected)) selected = filtered[0];
    if (selected) el('programPick').value = selected.id;
    el('programPick').disabled = !filtered.length;
  }
  function draw() {
    const year = Number(el('fiscalYear').value),
      mode = el('displayMeasure').value;
    const program = observations(selected?.years ?? {}, years);
    const extent = (rows) => {
      const values = rows
        .flatMap((p) => [mode !== 'cumulative' ? p.value : null, mode !== 'annual' ? p.total : null])
        .filter((v) => v != null);
      const lo = Math.min(0, ...values),
        hi = Math.max(0, ...values);
      return [lo, hi === lo ? 1 : hi];
    };
    const bounds = extent([...annual, ...program]);
    el('countryStats').innerHTML = stats(annual[years.indexOf(year)], year === release.partialYear);
    el('countryChart').innerHTML = chart(annual, bounds, year, mode, country.name);
    header.querySelector('.chartKey').children[0].hidden = mode === 'cumulative';
    header.querySelector('.chartKey').children[1].hidden = mode === 'annual';
    if (options.length) {
      const notes =
        selected?.notes.filter(
          (r, i, all) => all.findIndex((x) => x.url === r.url && x.text === r.text) === i,
        ) ?? [];
      const monitored = selected?.observed ?? [];
      const card = (n) =>
        `<article class="impactNote"><p>${esc(n.text)}</p><p>${esc(n.scope)}</p>${safeLink(n.url, n.label)}</article>`;
      const observationsTable = monitored.length
        ? `<details class="disclosure"><summary>Reported indicators (${monitored.length})</summary>
        <div class="tablewrap"><table><thead><tr><th>Indicator</th><th>Reported value</th><th>Baseline</th><th>Year</th><th>Source</th></tr></thead><tbody>
        ${monitored.map((r) => `<tr><td>${esc(r.indicator)}</td><td>${esc(r.value)}</td><td>${esc(r.baseline ?? '—')}</td><td>${esc(r.year ?? '—')}</td><td>${safeLink(r.url, r.method)}<br>${esc(r.scope)}</td></tr>`).join('')}</tbody></table></div></details>`
        : '';
      el('selectedProgram').innerHTML = selected
        ? `
        ${Object.keys(selected.years).length ? stats(program[years.indexOf(year)], year === release.partialYear) : ''}
        ${chart(program, magnified ? extent(program) : bounds, year, mode, selected.title)}
        ${Object.keys(selected.years).length ? `<button class="linkBtn" id="programScale">${magnified ? 'Restore shared dollar scale' : 'Magnify program chart'}</button>` : ''}
        <h3 class="impactHeading">Impact</h3>${
          notes.length
            ? notes.slice(0, 2).map(card).join('') +
              (notes.length > 2
                ? `<details class="disclosure"><summary>More findings (${notes.length - 2})</summary>${notes.slice(2).map(card).join('')}</details>`
                : '')
            : monitored.length
              ? card({
                  text: monitored[0].indicator + ' · ' + monitored[0].value,
                  label: monitored[0].method,
                  scope: monitored[0].scope,
                  url: monitored[0].url,
                })
              : '<p>No measured result linked to this program in the reviewed sources.</p>'
        }${observationsTable}`
        : '<p>No matching program.</p>';
      if (el('programScale'))
        el('programScale').onclick = () => {
          magnified = !magnified;
          draw();
          el('programScale').focus({ preventScroll: true });
        };
    }
    const val = (n) => (n == null ? '—' : money(n));
    el('dollarValues').lastElementChild.innerHTML =
      `<p>Current U.S. dollars. Cumulative figures sum reported disbursements from FY ${years[0]}. A dash indicates no reported amount. A dashed line carries the reported cumulative balance across gaps. FY ${release.partialYear} is partial. Project results apply to the activity and population studied. ${safeLink(fa, 'ForeignAssistance.gov')}</p>
      <div class="tablewrap"><table><thead><tr><th>FY</th><th>Country annual</th><th>Country cumulative</th><th>Program annual</th><th>Program cumulative</th></tr></thead><tbody>
      ${annual.map((p, i) => `<tr><td>${p.year}</td><td>${val(p.value)}</td><td>${val(p.total)}</td><td>${val(program[i].value)}</td><td>${val(program[i].total)}</td></tr>`).join('')}</tbody></table></div>`;
  }
  if (options.length) {
    populate();
    el('programSearch').oninput = () => {
      magnified = false;
      populate();
      draw();
    };
    if (el('withResults')) el('withResults').onchange = el('programSearch').oninput;
    el('programPick').onchange = (e) => {
      selected = byId.get(e.target.value);
      magnified = false;
      draw();
    };
  }
  el('fiscalYear').onchange = el('displayMeasure').onchange = draw;
  draw();
}

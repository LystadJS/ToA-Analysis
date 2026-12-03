import { esc, num, present, safeLink } from './format.js';

const countryName = {USA:'United States',CHN:'China'};
const sections = [
  ['What was received', ['Receipt','In-kind receipt'], 'Receipt by a named local payee remains unverified.'],
  ['Other financing evidence', ['Financing'], ''],
  ['What changed', ['Result'], 'A measured change remains unverified for this intervention.'],
  ['Reviews and qualifications', ['Review'], '']
];

function caseDetails(rows) {
  const first = rows[0];
  const sectionsHtml = sections.map(([title,kinds,empty]) => {
    const claims = rows.filter(row => kinds.includes(row.kind));
    if (!claims.length) return empty ? '<h4>'+title+'</h4><p class="hint">'+empty+'</p>' : '';
    const items = claims.map(row => {
      const amount = present(row.amount_cents) ? esc(row.currency)+' '+num(row.amount_cents/100)+' · ' : '';
      const source = safeLink(row.url,row.source_title+' · '+row.locator);
      return '<li><strong>'+amount+esc(row.measure)+'</strong><div>'+esc(row.statement)+'</div>'+
        '<small>'+esc(row.period)+' · '+esc(row.scope)+'</small><div>'+source+'</div></li>';
    }).join('');
    return '<h4>'+title+'</h4><ul>'+items+'</ul>';
  }).join('');
  return '<p class="trace-meta">'+esc(countryName[first.provider])+' · '+esc(first.channel)+'</p>'+
    '<p><strong>'+esc(first.actor)+'</strong> → '+esc(first.recipient)+'</p>'+sectionsHtml;
}

function reviewDetails(review,catalogue) {
  if (!review.programs.length) return '<p>No completed, individually priced facility qualified for this country’s ranking.</p>';
  const entries = review.programs.map(p => {
    const searches = review.searches.filter(r => r.project_key === p.project_key);
    const studies = review.reports.filter(r => r.project_key === p.project_key).map(r =>
      '<p>'+esc(r.summary)+' '+esc(r.limitation)+' '+safeLink(r.url,r.evaluator+' · '+r.evidence)+'</p>').join('');
    const trail = searches.map(s => {
      const source = catalogue.get(s.source_id);
      const leads = JSON.parse(s.leads);
      const matches = leads.map(h => '<li>'+(safeLink(h.url,h.title) || esc(h.title))+'</li>').join('');
      return '<li>'+safeLink(source.publisher_url,source.title)+' · '+num(s.match_count)+' candidate(s)'+
        (matches ? '<details><summary>Show candidates</summary><ul>'+matches+'</ul></details>' : '')+'</li>';
    }).join('');
    return '<details><summary>'+esc(p.rank+'. '+p.title)+'</summary><p>'+esc(p.measure)+' · USD '+num(p.amount_cents/100)+
      '. '+safeLink(p.citation,'Facility record')+'</p><p>'+esc(p.status)+'. '+esc(p.screening_note)+' '+
      safeLink(p.screening_url,'Completion source')+'</p>'+studies+'<ul>'+trail+'</ul></details>';
  }).join('');
  return '<p>Up to five completed facilities per country, ranked by disclosed commitment. Six archived catalogues were searched on '+
    esc(review.searches[0].review_as_of)+'. A candidate needs full-text review before it can support a finding.</p>'+entries;
}

export function mountProjectTrace(root,trace,catalogue) {
  const cases = new Map();
  for (const row of trace.claims) {
    const key = row.provider+'|'+row.case_id;
    if (!cases.has(key)) cases.set(key,[]);
    cases.get(key).push(row);
  }
  const entries = [...cases.entries()];
  const paired = rows => rows.some(r => r.kind === 'Result') && rows.some(r => r.kind === 'Receipt' || r.kind === 'In-kind receipt');
  entries.sort(([,a],[,b]) => b[0].featured-a[0].featured || Number(paired(b))-Number(paired(a)));
  const options = entries.map(([key,rows]) =>
    '<option value="'+esc(key)+'">'+esc(rows[0].title)+' · '+esc(rows[0].actor)+'</option>').join('');
  const claims = entries.length ? '<label for="tracePick">Intervention</label><select id="tracePick">'+options+
    '</select><article id="traceClaims" aria-live="polite"></article>' :
    '<p>No individually sourced receipt, sponsor disclosure or result has been linked in this register for this country.</p>';
  root.innerHTML = '<h2 id="traceTitle" tabindex="-1">Project receipts and results</h2>'+claims+
    '<details id="chinaTraceReview"><summary>China-financed projects · evaluation search ('+trace.china_review.programs.length+
    ')</summary><div class="trace-review"></div></details>';
  if (entries.length) {
    const pick = root.querySelector('#tracePick');
    const article = root.querySelector('#traceClaims');
    const render = () => { article.innerHTML = caseDetails(cases.get(pick.value)); };
    pick.onchange = render;
    render();
  }
  const review = root.querySelector('#chinaTraceReview');
  review.ontoggle = () => {
    const region=review.querySelector('.trace-review');
    if (review.open && !region.hasChildNodes()) region.innerHTML=reviewDetails(trace.china_review,catalogue);
  };
}

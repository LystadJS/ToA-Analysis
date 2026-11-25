import { money } from './format.js';

// The research tables also contain plans, related studies and financing disclosures.
// Only the directly labelled evaluations enter the evaluation highlights.
const directLabels = new Set([
  'Evaluation surveyed outage outcomes', 'BRIGHT program long-term impact evaluation',
  'Government monitoring and programme evaluation', 'Implementer-commissioned final programme evaluation',
  'Inspector General program evaluation', 'Inspector General programme evaluation',
  'Inspector General audit and program evaluation','Mixed evaluation findings','Performance evaluation',
]);
const evaluationLabel = label => directLabels.has(label) ||
  /^(?:Independent (?:final|interim)|Final)\b.*\bevaluation\b/i.test(label) && !/located|status|scope/i.test(label);

const reportedLabels = new Set([
  'Implementer-reported result','MCC project monitoring','Audited offtaker results',
  'Commercial operations and project results','Commissioning and reported operating results',
  'Implementer delivery monitoring','Implementer monitoring','Implementer monitoring and donor corroboration',
  'MCC closeout disbursements and mixed income results','MCC closeout monitoring','Monitored generation and flood recovery',
  'Official closeout monitoring','Official implementation monitoring','Peer-reviewed operational analysis',
  'Program monitoring of electricity delivered','Project monitoring report on startup','Project operating milestone',
  'Borrower-reported operating milestone','Mine operator-reported production milestone','Mine production milestone',
  'Operator production milestone','Operator-reported production milestone','Operator-reported operating milestone',
  'Regulatory operating milestone','Issuer-reported production milestones',
]);

export function projectFindings(tables, code) {
  const ranked = tables['ranked-programs-and-deals'];
  const locations = new Map(), eligibleFinance = new Set();
  const countryCol = ranked.columns.indexOf('iso3'), locationCol = ranked.columns.indexOf('verified_location_iso3');
  const projectCol = ranked.columns.indexOf('project_key'), rankCol = ranked.columns.indexOf('rank');
  for (const row of ranked.rows) {
    if (row[countryCol] !== code) continue;
    locations.set(row[projectCol],row[locationCol]);
    if (!row[locationCol] || row[locationCol] === code) eligibleFinance.add(row[rankCol]);
  }
  const studies = [], reported = [];
  for (const key of ['reviewed-live-findings','ranked-live-findings']) {
    const {columns,rows} = tables[key];
    for (const row of rows) {
      if (row[columns.indexOf('iso3')] !== code) continue;
      const item = Object.fromEntries(columns.map((col,i) => [col,row[i]]));
      const location = locations.get(item.project_key);
      if (location && location !== code) continue;
      if (evaluationLabel(item.evidence_type)) studies.push(item);
      else if (reportedLabels.has(item.evidence_type)) reported.push(item);
    }
  }
  // Prefer impact studies and quantified findings, including null and mixed results.
  const priority = r => (/impact/i.test(r.evidence_type) ? 2 : 0) + (/\d/.test(r.finding) ? 1 : 0);
  studies.sort((a,b) => priority(b) - priority(a));
  return {studies,reported,eligibleFinance};
}

export function talkingPoints(profile, review, payment, catalogue, findings, country, otherResults) {
  const points = [], usedUrls = new Set(), usedProjects = new Set();
  function study(project, text, label, url) {
    if (points.length >= 5 || usedUrls.has(url) || usedProjects.has(project)) return;
    points.push({heading:project,text,source:label,url});
    usedUrls.add(url);
    usedProjects.add(project);
  }
  for (const report of review.reports.filter(r => r.eligibility === 'Donor or host evaluation')) {
    const project = review.programs.find(p => p.project_key === report.project_key);
    study(project.title,report.summary + ' ' + report.limitation,report.title + ' (' + report.published + ')',report.url);
  }
  for (const r of findings.studies) {
    // The programme ledger and compact review both cite the Nampula water-point study.
    if (r.project_id === 'moz-rural' && review.reports.some(p => p.report_id === '6336')) continue;
    study(r.title,r.finding + ' ' + r.scope,r.evidence_type,r.url);
  }
  for (const r of profile.evidence) {
    if (points.length >= 5 || (r.method === 'Difference in differences' && review.reports.some(p => p.eligibility === 'Donor or host evaluation'))) continue;
    points.push({heading:r.indicator, text:r.project + '. ' + r.statement + '. ' + r.interpretation,
      source:r.method + ' · ' + r.locator,url:r.citation,result:r.id});
  }
  for (const r of findings.reported) {
    if (profile.evidence.some(e => e.project === r.title)) continue;
    study(r.title,r.finding + ' ' + r.scope,r.evidence_type,r.url);
  }
  for (const r of otherResults) {
    if (points.length >= 5) break;
    if (usedProjects.has(r.heading)) continue;
    points.push(r);
    usedProjects.add(r.heading);
  }
  if (points.length < 2 && payment?.value != null) points.push({
    heading:'U.S. disbursements',text:'In FY ' + payment.year + ', the sector file recorded ' + money(payment.value) +
      ' in disbursements attributed to ' + country.name + '. These include payments to implementing partners.',
    source:'ForeignAssistance.gov sector file',url:catalogue.get('us_sector_review').download_url,
  });
  const p = review.programs.find(r => findings.eligibleFinance.has(String(r.rank)));
  if (points.length < 2 && p) {
    points.push({heading:p.title, text:p.organization + ' · ' + p.measure + ' · ' + money(p.amount_cents/100) +
      (p.year ? ' (' + p.year + ').' : '.') + ' The financing record documents the amount and instrument.',
      source:'Project financing record',url:p.citation});
  }
  if (points.length < 2) points.push({heading:'Evaluation coverage',
    text:review.programs.length ? 'The six-catalogue review recorded ' + review.programs.length + ' ranked programs or deals for ' + country.name + '. The project section gives the screening decision and sources for each.' :
      'The six-catalogue review had no individually priced U.S.-linked project eligible for ranking in ' + country.name + '.',
    source:'Ranking and search methods',anchor:'#reviewMethods'});
  if (points.length < 2) points.push({heading:'Funding coverage',
    text:'The U.S. sector file has no disclosed annual disbursement for ' + country.name + ' in this release. The amount is unknown.',
    source:'ForeignAssistance.gov sector file',url:catalogue.get('us_sector_review').download_url});
  return points.slice(0,5);
}

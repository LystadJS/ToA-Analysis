import { money } from './format.js';

export function talkingPoints(profile, review, payment, catalogue) {
  const evaluated = review.reports.filter(r => r.eligibility === 'Donor or host evaluation');
  const seen = new Set();
  const points = [];
  for (const study of evaluated) {
    if (seen.has(study.project_key)) continue;
    seen.add(study.project_key);
    points.push({
      heading: 'Evaluation result',
      text: study.summary + ' ' + study.limitation,
      source: study.title,
      url: study.url,
    });
  }

  const indicators = new Set();
  for (const evidence of profile.evidence) {
    if (points.length >= 2 || indicators.has(evidence.indicator)) continue;
    // The same comparison-group estimate can appear in the monitoring ledger.
    if (evaluated.length && evidence.method === 'Difference in differences') continue;
    indicators.add(evidence.indicator);
    points.push({
      heading: evidence.indicator,
      text: evidence.statement + '. ' + evidence.project + '.',
      source: catalogue.get(evidence.source_id)?.title ?? 'Source record',
      url: evidence.citation,
      result: evidence.id,
    });
  }

  const hasMeasuredResults = points.length > 0;
  if (points.length < 2 && payment?.value != null) {
    points.push({
      heading: 'U.S. funding context',
      text: 'U.S. government disbursements attributed to this recipient totaled ' + money(payment.value) +
        ' in FY ' + payment.year + '. These amounts can include payments to implementing partners.',
      source: 'ForeignAssistance.gov sector file',
      url: catalogue.get('us_sector_review').download_url,
    });
  }
  if (points.length < 2 && profile.goods.length) {
    points.push({
      heading: 'Bilateral trade context',
      text: profile.trade,
      source: 'U.S. Census Bureau goods trade',
      url: catalogue.get('census_goods').publisher_url,
    });
  }
  if (!hasMeasuredResults && points.length < 2) {
    const roster = profile.agreements.find(r => r.source_id === 'usun_toa');
    points.push({
      heading: 'Evidence coverage',
      text: 'The reviewed sources did not identify a measured result from a U.S. initiative for this jurisdiction.' +
        (roster ? ' ' + roster.status + '.' : ''),
      source: roster ? 'USUN participation roster' : 'Evaluation catalogue',
      url: roster?.citation ?? catalogue.get('threeie').publisher_url,
    });
  }
  return points.slice(0, 2);
}

import {esc, money, safeLink} from './format.js';

// Only create a sub-agency branch when its name appears on the source account.
const namedUnits = {
  'Department of Health and Human Services': ['Centers for Disease Control and Prevention',
    'National Institute of Mental Health','National Institute of Allergy and Infectious Diseases',
    'Food and Drug Administration','National Cancer Institute','Substance Abuse and Mental Health Services Administration'],
  'Department of Agriculture': ['Forest Service','Agricultural Research Service','Foreign Agricultural Service',
    'Food Safety and Inspection Service','Economic Research Service','National Institute of Food and Agriculture',
    'Commodity Credit Corporation','Animal and Plant Health Inspection Service',
    'Cooperative State Research, Education, and Extension Service'],
  'Department of the Interior': ['U.S. Fish and Wildlife Service','Insular Affairs','Office of the Secretary'],
  'Department of Justice': ['Bureau of Alcohol, Tobacco, Firearms and Explosives','Drug Enforcement Administration',
    'Federal Bureau of Investigation','United States Marshals Service'],
  'Department of Commerce': ['International Trade Administration','National Institute of Standards and Technology',
    'National Oceanic and Atmospheric Administration','Patent and Trademark Office'],
  'Department of Energy': ['National Nuclear Security Administration'],
  'Department of Homeland Security': ['Federal Emergency Management Agency'],
  'Department of Transportation': ['Federal Aviation Administration','Federal Highway Administration',
    'National Highway Traffic Safety Administration'],
  'Executive Office of the President': ['Office of Management and Budget'],
};
const branchLabels = {
  greenbook:'Historical economic assistance accounts', dfc:'Development finance projects',
  gates:'Foundation grants', ppi:'Infrastructure projects', pacific:'Pacific activities',
  ftf:'Feed the Future', moz:'Evaluated activities', mcc:'Compact programs', sector:'Sector records',
};
function group(map, key) {
  if (!map.has(key)) map.set(key,new Map());
  return map.get(key);
}
const sorted = map => [...map].sort(([a],[b]) => a.localeCompare(b));
const extent = years => {
  if (!years.length) return 'Year unreported';
  const min = Math.min(...years), max = Math.max(...years);
  return min === max ? String(min) : min + '–' + max;
};

export function mountAgencyTree(root, programs, contributions, review, profile, sources) {
  const agencies = new Map();
  const aliases = new Map([
    ['USAID','U.S. Agency for International Development'],
    ['U.S. Export-Import Bank','Export-Import Bank of the United States'],
  ]);
  function entry(actor, groupName, name, details) {
    const entries = group(group(agencies, aliases.get(actor) ?? (actor || 'Contributor unspecified')), groupName);
    if (!entries.has(name)) entries.set(name, {years:[], ...details});
    return entries.get(name);
  }
  for (const r of contributions.accounts) {
    const account = r.account.replace(/Centers (?:for|and) Disease Control(?: and Prevention)?/i,'Centers for Disease Control and Prevention');
    const unit = namedUnits[r.actor]?.find(name => account.includes(name));
    const item = entry(r.actor,unit ? unit + ' · funding accounts' : 'Federal funding accounts',
      r.account + ' (' + r.id + ')',{source:'funding_agency',cents:0});
    item.years.push(r.year);
    item.cents += r.cents;
  }
  for (const p of programs) {
    if (p.provider !== 'USA' || !branchLabels[p.source_id]) continue;
    const [compact,activity] = p.source_id === 'mcc' ? p.name.split(' — ') : [];
    const item = entry(p.actor,activity ? compact + ' · compact programs' : branchLabels[p.source_id],activity ?? p.name,{source:p.source_id, record:p.id});
    if (p.year != null) item.years.push(p.year);
  }
  for (const p of review.programs) {
    const item = entry(p.organization,'Ranked programs and deals',p.title,{citation:p.citation, source:p.source_id});
    if (p.year != null) item.years.push(p.year);
  }
  for (const r of contributions.exim) {
    const item = entry('Export-Import Bank of the United States','Export credit authorizations',
      r.name + ' · ' + r.deal + ' / ' + r.id,{source:'exim',amount:r.cents,product:r.product});
    item.years.push(r.year);
  }
  for (const r of profile.organizations) {
    if (agencies.has(aliases.get(r.name) ?? r.name)) continue;
    const item = entry(r.name,'Documented role',r.status,{source:r.source_id,citation:r.citation});
    item.years.push(...[r.first_year,r.last_year].filter(y => y != null));
  }
  const nodes = sorted(agencies);
  root.innerHTML = nodes.length ? `<p class="hint">Expand a contributor to see its named units, accounts and programs. Account amounts are net disbursements across the years shown.</p>
    <div class="treeRoots">${nodes.map(([actor, groups],i) => `<details class="agencyNode"><summary>${esc(actor)}</summary>
      <div class="treeBranches">${sorted(groups).map(([label,items],j) => `<details data-branch="${i}:${j}"><summary>${esc(label)} <small>${items.size.toLocaleString()}</small></summary></details>`).join('')}</div></details>`).join('')}</div>` :
    '<p class="emptymsg">No U.S. agencies, accounts or programs are documented for this country in these sources.</p>';
  root.addEventListener('toggle', event => {
    const el = event.target;
    if (!el.open || !el.dataset.branch || el.querySelector('ul')) return;
    const [i,j] = el.dataset.branch.split(':').map(Number);
    const items = sorted(nodes[i][1])[j][1];
    el.insertAdjacentHTML('beforeend','<ul>' + sorted(items).map(([name,r]) => {
      const basis = r.cents != null ? ' · Net disbursements ' + money(r.cents/100) :
        r.amount != null ? ' · Authorized ' + money(r.amount/100) : '';
      const link = r.record ? `<button class="linkBtn" data-program="${esc(r.record)}" data-provider="USA">Source record</button>` :
        safeLink(r.citation ?? sources.get(r.source)?.download_url,'Source');
      return `<li><strong>${esc(name)}</strong><small>${esc(extent(r.years))}${esc(basis)}${r.product ? ' · ' + esc(r.product) : ''} · ${link}</small></li>`;
    }).join('') + '</ul>');
  },true);
}

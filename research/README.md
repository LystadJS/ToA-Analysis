# Programme spending and results research

This is an in-progress evidence register for the Trade over Aid atlas. The first pass covers named projects linked from country-profile evidence. The separate appendix preserves the ranked programme and deal inventory and its historical search trail. Live follow-up and project-level expenditure reconciliation remain open for the ranked appendix.

Run:

```sh
python scripts/export_program_research.py artifacts/atlas-build/snapshot.json artifacts/program-research
```

The profile register is sorted by country and sector. A country-sector subtotal includes identified whole-project public disbursements or expenditures only. A blank subtotal means the register has yet to verify a comparable whole-project amount. It is not a zero-spending claim. The Mozambique line covers rural water-point construction contracts and therefore appears only in the project-level payments file. Do not sum the ranked dollar amounts. The rankings use different measures, including authorizations, commitments, sponsor equity, obligations and selected cumulative disbursements. Do not reconcile one project's progress or outcomes against a parent compact's total unless the scopes are expressly identified.

Live search was undertaken on 25 November 2026 using programme names, country, implementer, phase and report-type terms. Source links in the profile inventory include located sources for further inspection. Rows in the live findings export have reviewed claims. The archived search trail retains six searches per ranked record plus the original screening evidence. Its historical statuses do not imply completion of the current live search.

## Open verification work

- Cross-check the Gambia IATI blackout values and units against the linked indicator PDF when accessible. Check for Solomon Islands tourism financial close or operating milestones.
- Inspect the full Malawi environment evaluation and avoid double-counting compact-level indicators with its project rows.
- Reconcile more closeout expenditures, especially Côte d’Ivoire, Ghana II, Liberia, Morocco II, Namibia, Niger, Senegal and El Salvador II.
- Expand direct live follow-up and sector mapping to ranked programmes and deals. Review local implementing agencies, closeout audits and independent literature even where the six archived catalogues produced no qualifying result.

The ranked appendix now includes 55 net MCC disbursement subtotals from the pinned FY2004–13 transaction archive, reconciled against the exact compact project ID and ranked obligation amount, plus 53 confirmed Pacific Aid Map disbursement totals. These are archived coverage amounts. Later actuals outside those sources need separate reconciliation.

## November 2026 MCC IATI transaction pass

The [FY26 Q4 MCC open-data release](https://catalog.data.gov/dataset/mcc-country-program-data-fy26q4-september) was retrieved through the IATI bulk cache. The manifest pins all 32 country XML files to their exact November 16 generation timestamp and SHA-256. The export reconciles 24 profile mappings and 55 historical ranked project IDs to parent projects and their direct transaction-bearing activities. It sums signed USD type 3 disbursements, excluding obligations and avoiding parent-child double counting. Publisher references can repeat with different amounts. Repeated references and exact same-reference/date/amount rows are counted in the output for review, with published rows retained.

Rebuild after obtaining the manifest's exact XML files under `data/cache/mcc-iati/ISO3.xml`:

```sh
python scripts/export_mcc_iati.py data/cache/mcc-iati artifacts/program-research
```

Use the IATI-only country-sector file for sector subtotals on that basis. Never add its subtotals to the closeout-based sector file or to the historical ranked archive. The comparison export exposes differences in reported amounts and timing without assigning an unverified cause. Across the two scopes several project IDs recur, so never sum the profile and ranked views together. This financial pass does not close the live outcomes review.

The IATI monitoring exports retain published indicator descriptions, baselines, periods, targets, and actual strings from the exact projects and their immediate activities. Blank or placeholder actuals are marked separately. Indicator period dates are reporting windows. Monitoring observations do not assign causality or substitute for independent evaluations.

## Ranked country-sector grouping

The ranked coverage export groups all 817 records by recipient, source, and published sector or product classification. These source schemes are deliberately retained. An EXIM export-product label, for example, need not be the sector of the foreign borrower. A multisection programme can retain several published sector labels in one group rather than multiplying its amounts across sectors. Two Pacific records could not be assigned a Lowy sector with an exact transaction-sum reconciliation, and a further 18 records have no usable label in their matched source. The 108 archived disbursement records reconcile exactly from the detailed rows to the grouped subtotals. IATI and closeout totals remain in their separately scoped exports.

The ranked closeout spending file records official project totals where the project in the closed compact report matches the ranked ID. These amounts are alternate source totals and are not added to IATI or archived disbursements.

Two Pacific Aid Map records attributed to Niue are retained in the historical ranked table, but excluded from the ranked country-sector totals. Their titles and descriptions match U.S. Fish and Wildlife Service summaries for projects in Cameroon and Nigeria. The grouped ranked output therefore contains 815 included records and 106 archival disbursement records. The source-reported Niue amounts remain available for audit without implying that they were disbursed to Niue.

The ranked country-sector coverage table attributes verified location corrections to
the destination country, while the ranked program inventory retains its original
country and includes the verified destination and citation. Rank remains the source
country rank. Sector subtotals contain archived disbursements only. EXIM authorizations
can change a country's record count without adding to its disbursed subtotal.

Verified product corrections take precedence in ranked country-sector coverage. The
ranked inventory preserves the original sector label alongside the correction and citation.

`ranked-finance-observations.csv` lists supplemental financial figures by verified
country and sector. Amounts retain their reported currency and accounting measure.
Consult period and scope before comparing rows. Receipts, loan draws, balances,
accrual expenses and recipient disbursements describe different flows or stocks.
This table is supplemental to the archived disbursement subtotals.

# How much U.S. spending did the atlas capture?

The earlier atlas contained **$767.87 billion** of the **$783.63 billion** that the federal government subsequently reported for atlas countries and territories over FY2001–25. That puts coverage at **98.0%** for comparable geography. Across the government's entire foreign assistance register, including worldwide and regional allocations, the earlier atlas captured **69.9%**. These ratios compare dollars. They do not measure the share of programs evaluated. [ForeignAssistance.gov downloads](https://foreignassistance.gov/data)

| Fiscal years | Earlier atlas | Federal report for atlas geography | Earlier atlas share | Federal report, all geography |
| --- | ---: | ---: | ---: | ---: |
| 2001–25 | $767.87B | $783.63B | 98.0% | $1,099.12B |
| 2024 | $42.90B | $46.55B | 92.1% | $71.58B |
| 2025 | $19.88B | $31.45B | 63.2% | $47.75B |
| 2026 through the September 2 extract | — | $6.69B | — | $10.72B |

## Where the difference comes from

Of the **$331.25 billion** difference between all officially reported assistance and the earlier atlas, **$315.49 billion** was reported outside the atlas geography. The government assigned $230.45 billion to “World” and the balance to regional, historical and other recipient labels. These records do not supply an individual atlas country to which the full amount can be assigned.

The remaining **$15.76 billion** was the net change within the atlas geography. Country-year increases totaled $15.82 billion and decreases totaled $58.03 million. FY2025 accounts for $11.58 billion of the net change. The largest country increases that year were Israel ($3.31 billion), Ukraine ($1.45 billion) and Jordan ($505 million). By sector, stabilization operations and security sector reform increased by $6.07 billion, protection and assistance by $1.42 billion and HIV/AIDS by $1.34 billion. The country and sector figures describe the same transactions from different perspectives. Later reporting, reclassification and corrections can all change a total. The files do not identify the reason for every revision.

## How much can be traced to programs?

Within the updated $783.63 billion country total, **$753.56 billion** had an activity identifier and a usable published title. The remaining **$30.07 billion** is included in the country charts. The underlying entries have missing or undisclosed identifiers or titles. Some published titles refer to a broad program or administrative account.

Using the recipient, managing agency and MCC project number, **$7.87 billion** could be linked directly to MCC projects in the prior research. Of that, **$528.70 million** went to the six projects with a verified donor or host evaluation in the original ranked review. The subsequent research includes additional studies. A finding may apply only to one component or group of participants. [Review methods](Evaluation-review.md)

## What the federal budget shows

OMB reports **$99.80 trillion** in actual federal outlays over FY2001–25. The government's reported foreign assistance was about **1.10%** of that total. In FY2025, the September Treasury Statement reported $7.010 trillion of outlays, and OMB's later historical table reported $7.011 trillion. These government-wide totals include domestic programs and interest. Neither provides a recipient-country breakdown. Foreign assistance is the comparable denominator for the coverage calculation above. Other federal spending overseas, including general defense operations and procurement, would require its own accounting. [OMB Historical Table 1.1, XLSX](https://www.whitehouse.gov/wp-content/uploads/2026/04/hist01z1_fy2027.xlsx) · [Treasury Monthly Treasury Statements](https://fiscaldata.treasury.gov/datasets/monthly-treasury-statement/)

## Reproducing the comparison

The earlier atlas series comes from the sector-disbursement records in commit `8b72bdc434d6bd99e48460e0f73b6feda57f303b`. Its funding-agency series uses a different source vintage and appears separately in the workbook. The refreshed country and activity files are the September 2, 2026 publisher downloads. FY2026 is partial. All figures are net nominal U.S. dollars. The build preserves signed adjustments, compares the country and activity files for every recipient and fiscal year, and checks the historical atlas totals against the earlier sector file. [Assistance file checksums](../data/spending_sources.tsv) · [Federal budget file checksums](../data/spending_report_sources.tsv) · [Workbook build instructions](../README.md#federal-spending-reconciliation)

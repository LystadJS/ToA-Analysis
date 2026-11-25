"""Compare the previous atlas payment series, federal disbursement registers and OMB actual outlays."""

from collections import Counter
from decimal import Decimal
import base64
import hashlib
import json
from pathlib import Path
import zlib

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

from federal_spending import canonical, read, verified_files

ROOT = Path("artifacts")
CACHE = ROOT / "atlas-build"
OUT = ROOT / "US-spending-reconciliation.xlsx"
BASIS = "8b72bdc434d6bd99e48460e0f73b6feda57f303b"


def decode(s):
    return json.loads(zlib.decompress(base64.b64decode(s), 47))


def dollars(cents):
    return Decimal(cents) / 100


def sheet(book, name, headers, rows, percent=(), widths=()):
    ws = book.create_sheet(name)
    ws.append(headers)
    for r in rows:
        ws.append(r)
    for cell in ws[1]:
        cell.fill = PatternFill("solid", fgColor="23483F")
        cell.font = Font(color="FFFFFF", bold=True)
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[1].height = 40
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = ws.dimensions
    for i in range(1, len(headers) + 1):
        ws.column_dimensions[get_column_letter(i)].width = widths[i - 1] if i <= len(widths) else 22
    for row in ws.iter_rows(min_row=2):
        for i, cell in enumerate(row):
            if isinstance(cell.value, (int, float, Decimal)) and headers[i] not in {"FY", "Coverage years"}:
                cell.number_format = "0.0%" if i in percent else "#,##0.##;[Red](#,##0.##);0"
    return ws


def build():
    manifests = ("data/spending_sources.tsv", "data/spending_report_sources.tsv")
    files = verified_files(*manifests)
    snap = json.loads((CACHE / "snapshot.json").read_text())
    published = json.loads((CACHE / "federal-spending.json").read_text())
    names = {c["iso3"]: c["name"] for c in snap["countries"]}
    legacy, agency, official = {}, Counter(), {}
    labels = {}
    for code in names:
        old = decode(snap["contributors"]["scopes"][code])
        for r in old["benchmark"]:
            legacy[code, r["year"]] = dollars(r["total_cents"])
        for r in old["rows"]:
            if r["source"] == "funding_agency":
                agency[code, r["year"]] += dollars(r["cents"])
    for r in read(files["official_country"]):
        if r["Transaction Type Name"] == "Disbursements":
            code, y = canonical(r["Country Code"]), int(r["Fiscal Year"])
            assert (code, y) not in official
            official[code, y] = int(r["current_amount"])
            labels[code] = r["Country Name"]

    manifest = next(r for r in read("data/audit_sources.tsv", "\t") if r["source_id"] == "us_sector_review")
    sector_path = Path("data/cache") / manifest["file_name"]
    with sector_path.open("rb") as f:
        assert hashlib.file_digest(f, "sha256").hexdigest() == manifest["sha256"]
    archive_check, old_sectors, sector_names = Counter(), Counter(), {}
    for r in read(sector_path):
        code, y = canonical(r["Country Code"]), int(r["Fiscal Year"])
        if code in names and r["Transaction Type Name"] == "Disbursements":
            amount = Decimal(r["current_amount"])
            archive_check[code, y] += amount
            old_sectors[y, r["US Sector ID"]] += amount
            sector_names[r["US Sector ID"]] = r["US Sector Name"]
    assert dict(archive_check) == legacy
    new_sectors = {}
    for r in read(CACHE / "federal-spending.sectors.csv"):
        new_sectors[int(r["fy"]), r["sector_id"]] = int(r["current_usd"])
        sector_names[r["sector_id"]] = r["sector"]
    outlays = {}
    omb = load_workbook(files["omb_outlays"], read_only=True, data_only=True)
    cells = list(omb.active.values)
    assert cells[1][0] == "(in millions of dollars)" and cells[3][2] == "Outlays"
    for row in cells:
        if str(row[0]).isdigit() and int(row[0]) >= 2001:
            outlays[int(row[0])] = int(row[2]) * 1_000_000

    treasury = {}
    for r in json.loads(files["treasury_outlays"].read_text())["data"]:
        year = int(r["record_date"][:4])
        assert r["record_date"] == f"{year}-09-30" and r["src_line_nbr"] == "28" and year not in treasury
        treasury[year] = Decimal(r["current_month_gross_outly_amt"])
    assert set(treasury) == set(range(2015, 2027))
    years = published["years"]
    details = []
    metrics = {y: Counter() for y in years}
    for code in sorted(names):
        new = decode(published["scopes"][code])
        for y in years:
            k = code, y
            if k not in legacy and k not in official and k not in agency:
                continue
            prior = legacy.get(k)
            current = official.get(k)
            a = new["reconciliation"].get(str(y), {})
            paid = a.get("activity", 0)
            assert new["annual"].get(str(y)) == current and paid == (current or 0)
            unidentified = a.get("unidentified", 0)
            named = paid - unidentified
            delta = (current or 0) - (prior or 0)
            m = metrics[y]
            m.update(
                dict(
                    atlas=prior or 0,
                    matched=current or 0,
                    agency=agency.get(k, 0),
                    named=named,
                    unidentified=unidentified,
                    mcc=a.get("matched_mcc", 0),
                    studied=a.get("archive_studied", 0),
                    higher=max(delta, 0),
                    lower=max(-delta, 0),
                )
            )
            details.append(
                [
                    y,
                    code,
                    names[code],
                    prior,
                    agency.get(k),
                    current,
                    delta if y <= 2025 else None,
                    named,
                    unidentified,
                    a.get("matched_mcc"),
                    a.get("archive_studied"),
                ]
            )
    outside = []
    for (code, y), amt in sorted(official.items()):
        if code in names:
            continue
        kind = (
            "Worldwide"
            if code == "WLD"
            else "Regional"
            if "region" in labels[code].lower()
            else "Other / historical"
        )
        outside.append([y, code, labels[code], kind, amt])
        metrics[y][kind] += amt
    for y, m in metrics.items():
        m["outside"] = sum(m[k] for k in ("Worldwide", "Regional", "Other / historical"))
        m["all"] = m["matched"] + m["outside"]
        m["revision"] = m["matched"] - m["atlas"]
        m["difference"] = m["all"] - m["atlas"]
        assert m["all"] == sum(v for (c, yr), v in official.items() if yr == y)
        assert m["revision"] == m["higher"] - m["lower"]
        assert m["difference"] == m["outside"] + m["revision"]
        assert m["matched"] == sum(v for (yr, k), v in new_sectors.items() if yr == y)

    def ratio(a, b):
        return a / b if b else None

    def annual(label, m, whole, prior=True):
        return [
            label,
            m["all"],
            m["matched"],
            m["outside"],
            m["atlas"] if prior else None,
            m["agency"] if prior else None,
            m["revision"] if prior else None,
            m["difference"] if prior else None,
            ratio(m["atlas"], m["matched"]) if prior else None,
            ratio(m["atlas"], m["all"]) if prior else None,
            m["higher"] if prior else None,
            m["lower"] if prior else None,
            m["named"],
            m["unidentified"],
            m["mcc"],
            m["studied"],
            whole,
            ratio(m["all"], whole) if whole else None,
        ]

    combined = Counter()
    for y in range(2001, 2026):
        combined.update(metrics[y])
    total = annual("FY2001–25", combined, sum(outlays[y] for y in range(2001, 2026)))
    rows = [total] + [annual(y, metrics[y], outlays.get(y), y <= 2025) for y in reversed(years)]
    annual_heads = [
        "FY",
        "All official assistance",
        "Official in atlas geography",
        "Outside atlas geography",
        "Prior sector atlas",
        "Prior agency file",
        "Matched geography revision",
        "All assistance less prior atlas",
        "Prior / matched geography",
        "Prior / all assistance",
        "Country increases vs prior",
        "Country decreases vs prior",
        "Activity ID with usable title",
        "Unidentified title or ID",
        "Exact prior MCC project match",
        "Of which six archived evaluated projects",
        "All federal outlays (OMB)",
        "Foreign assistance / federal outlays",
    ]
    book = Workbook()
    cover = book.active
    cover.title = "Read first"
    cover.column_dimensions["A"].width = 33
    cover.column_dimensions["B"].width = 103

    def note(title, body):
        cover.append([title, body])
        idx = cover.max_row
        cover.cell(idx, 1).font = Font(bold=True, color="23483F", size=12)
        cover.cell(idx, 2).alignment = Alignment(wrap_text=True, vertical="center")
        cover.row_dimensions[idx].height = 68

    def bn(v):
        return f"${v / 1_000_000_000:,.2f}B"

    note(
        "U.S. spending coverage",
        "Fiscal years 2001–25, plus partial FY2026. Amounts throughout are net disbursements in nominal U.S. dollars. The annual sheet contains the exact amounts.",
    )
    note(
        "Comparable country spending",
        f"The prior atlas held {bn(combined['atlas'])} against {bn(combined['matched'])} in the newer federal report for the same 250 eligible country codes. The ratio is {total[8]:.1%}. Both files include revisions.",
    )
    note(
        "Worldwide assistance",
        f"Federal reporting included {bn(combined['all'])} across all geographic codes. Of the {bn(combined['difference'])} difference from the prior country atlas, {bn(combined['outside'])} was assigned to worldwide, regional or historical recipients and {bn(combined['revision'])} was the net difference inside the atlas geography.",
    )
    note(
        "Country-year revisions",
        "The recipient sheet shows signed changes. The increases and decreases columns on Annual sum positive and absolute negative changes separately so that offsets remain visible. A blank prior country-year means the atlas had no observation.",
    )
    note(
        "Named programs",
        f"The new activity ledger reconciles to the official country summary for every recipient-year. {bn(combined['named'])} inside the atlas geography has an activity ID and usable published title. Titles can describe broad accounts or operations. The remainder includes redacted or unspecified titles.",
    )
    note(
        "Measured impact",
        f"{bn(combined['mcc'])} in the new ledger maps by MCC project number to previously indexed projects. {bn(combined['studied'])} of that maps to the six projects with a verified donor or host evaluation in the original catalogue review. A study may cover a single component. Its existence does not establish an effect for every dollar. Other financed activities may have studies outside these links.",
    )
    note(
        "Federal budget context",
        "OMB Historical Table 1.1 gives total federal outlays including domestic programs and interest. The final column on Annual expresses foreign assistance as a share of that broader budget. Country-level assistance completeness uses the foreign assistance register.",
    )
    note(
        "Timing",
        "The two federal files served for this analysis were last modified September 2, 2026. FY2026 was still open. The ForeignAssistance.gov landing page advertises later updates. October changes are outside the pinned comparison. The prior atlas ends in FY2025, including a partial final vintage.",
    )
    note(
        "Reading a gap",
        "A revised amount can reflect later reporting, reclassification or corrections. Annual funding measures alone cannot identify the cause of each revision. Geographic allocations can pay implementers outside the recipient country. Treasury obligations, export-credit approvals, private grants and commitments are separate measures.",
    )
    sheet(book, "Annual", annual_heads, rows, percent=(8, 9, 17), widths=(17,))
    ordered = sorted(details, key=lambda r: (-r[0], -abs(r[6] or 0), r[1]))
    sheet(
        book,
        "Recipient and year",
        [
            "FY",
            "ISO",
            "Recipient",
            "Prior sector atlas",
            "Prior agency file",
            "New country summary",
            "New less prior sector",
            "Usable activity title",
            "Title or ID unavailable",
            "Exact prior MCC project match",
            "Six archived evaluated projects",
        ],
        ordered,
        widths=(11, 11, 35),
    )
    sectors = []
    for y, sid in set(old_sectors) | set(new_sectors):
        a, b = old_sectors.get((y, sid)), new_sectors.get((y, sid))
        sectors.append([y, sid, sector_names[sid], a, b, (b or 0) - (a or 0) if y <= 2025 else None])
    sheet(
        book,
        "Sector and year",
        [
            "FY",
            "Sector ID",
            "U.S. government sector",
            "Prior sector atlas",
            "New official ledger",
            "New less prior",
        ],
        sorted(sectors, key=lambda r: (-r[0], -abs(r[-1] or 0), r[1])),
        widths=(11, 13, 51),
    )
    sheet(
        book,
        "Outside geography",
        ["FY", "Source code", "Recipient label", "Scope", "Official disbursements"],
        sorted(outside, key=lambda r: (-r[0], -r[-1])),
        widths=(11, 16, 41, 22, 24),
    )
    sheet(
        book,
        "Federal outlays",
        [
            "FY",
            "OMB Table 1.1 actual",
            "September Treasury Statement",
            "OMB less September Treasury",
            "All official assistance",
            "Assistance / OMB outlays",
        ],
        [
            [
                y,
                outlays.get(y),
                treasury.get(y),
                outlays[y] - treasury[y] if y in outlays and y in treasury else None,
                metrics[y]["all"],
                ratio(metrics[y]["all"], outlays.get(y)),
            ]
            for y in reversed(years)
        ],
        percent=(5,),
        widths=(11, 27, 27, 30, 26, 25),
    )
    note(
        "Year-end Treasury statements",
        "The Federal outlays sheet compares actual outlays in OMB Historical Table 1.1 with September Monthly Treasury Statement Table 1, fiscal year to date, for FY2015–26. Later OMB historical figures can differ from the September statements. FY2026 assistance is partial and has no coverage ratio against full-year spending.",
    )
    sources = (
        [r for m in manifests for r in read(m, "\t")] + [manifest] + read("data/atlas_sources.tsv", "\t")
    )
    ws = sheet(
        book,
        "Sources",
        ["Report", "Publisher", "File used", "SHA-256"],
        [[r["title"], r["publisher_url"], r["download_url"], r["sha256"]] for r in sources],
        widths=(62, 45, 75, 70),
    )
    for row in list(ws.rows)[1:]:
        for c in row[1:3]:
            c.hyperlink = c.value
            c.style = "Hyperlink"
    note(
        "Source files",
        f"The Sources sheet identifies each pinned file. Prior atlas commit {BASIS}. The sector series controls the historical atlas total. The agency series is an alternate release vintage and can overlap it completely.",
    )
    book.save(OUT)
    assert load_workbook(OUT, read_only=True).sheetnames == book.sheetnames
    for row in rows[:5]:
        print(dict(zip(annual_heads, row)))
    print(
        "Top FY2025 country and sector changes",
        [r[:7] for r in ordered if r[0] == 2025][:6],
        sorted([r for r in sectors if r[0] == 2025], key=lambda r: -abs(r[-1]))[:5],
    )
    print(
        "Outside geography FY2001–25",
        {k: combined[k] for k in ("Worldwide", "Regional", "Other / historical")},
    )


if __name__ == "__main__":
    build()

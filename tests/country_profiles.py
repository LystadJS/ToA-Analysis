"""Verify that the 250 downloadable dossiers agree with the validated atlas."""
import base64
import csv
from decimal import Decimal
from pathlib import Path
import zlib
from atlas_data import CONTEXT_SOURCES, read_snapshot, parse, query
from collections import defaultdict

root = Path("artifacts")
snapshot = read_snapshot(root / "Trade-over-Aid-Atlas.html")
sections = ["Project receipts and results","U.S. bilateral goods trade", "Trade agreements, preferences and initiatives",
            "U.S. agencies and organizations", "Evidence of benefit from U.S.-linked programs",
            "Financing", "Reported host-country results", "Interpretation"]


def read(folder, name):
    with (folder / name).open() as f:
        return list(csv.DictReader(f))


def number(value):
    return Decimal(value) if value else None


goods = defaultdict(list)
for row in query("toa_us", """SELECT iso3, year, SUM(exports_usd) AS exports_usd, SUM(imports_usd) AS imports_usd
        FROM toa.us_goods_trade GROUP BY iso3,year ORDER BY iso3,year DESC"""):
    goods[row["iso3"]].append((row["year"], row["exports_usd"], row["imports_usd"]))

benefits = undated_only = 0
claims = defaultdict(list)
for provider,db in (("USA","toa_us"),("CHN","toa_china")):
    sql = """SELECT c.*,t.claim_id,t.kind,t.measure,t.amount_cents,t.currency,t.period,t.statement,t.scope,
             t.source_title,t.locator,t.url FROM toa.trace_case c JOIN toa.trace_claim t USING(iso3,case_id)"""
    for row in query(db,sql):
        claims[row["iso3"]].append(dict(provider=provider,**row))
def trace_key(row):
    return row["provider"],row["case_id"],row["claim_id"]
def csv_form(row):
    return {k:"" if v is None else str(v) for k,v in row.items()}

for code, profile in snapshot["profiles"].items():
    folder = root / "countries" / code
    evidence=parse(zlib.decompress(base64.b64decode(snapshot["project_traces"][code]),wbits=47))
    expected=sorted(claims[code],key=trace_key)
    assert sorted(evidence["claims"],key=trace_key)==expected,code
    assert sorted(read(folder,"project_evidence.csv"),key=trace_key)==list(map(csv_form,expected)),code
    for name,records in evidence["china_review"].items():
        actual=read(folder,"china_evaluation_"+name+".csv")
        assert actual==list(map(csv_form,records)),(code,name)
    activity=read(folder,"us_activity_disbursements.csv")
    federal=parse(zlib.decompress(base64.b64decode(snapshot["federalSpending"]["scopes"][code]),wbits=47))
    named={(r["activity_id"],r["fiscal_year"]):int(r["current_usd"]) for r in activity if r["activity_id"]}
    assert named=={(r["id"],year):amount for r in federal["programs"] for year,amount in r["years"].items()},code
    assert {r["fiscal_year"]:int(r["current_usd"]) for r in activity if not r["activity_id"]}=={
        year:r["unidentified"] for year,r in federal["reconciliation"].items()},code
    review = parse(zlib.decompress(base64.b64decode(snapshot["evaluations"][code]), wbits=47))
    portfolio = read(folder,"evaluation_programs.csv")
    assert [(int(r["rank"]),r["project_key"],int(r["amount_cents"]),r["status"]) for r in portfolio] == [
        (r["rank"],r["project_key"],r["amount_cents"],r["status"]) for r in review["programs"]],code
    findings = read(folder,"evaluation_findings.csv")
    assert {(r["report_id"],int(r["sequence"]),r["indicator"],number(r["value"]),r["unit"] or None) for r in findings} == {
        (r["report_id"],r["sequence"],r["indicator"],r["value"],r["unit"]) for r in review["findings"]},code
    brief = (folder / "brief.md").read_text()
    assert [line[3:] for line in brief.splitlines() if line.startswith("## ")] == sections, code
    assert profile["assessment"] in brief, code
    benefits += bool(profile["evidence"])
    undated_only += profile["undated_monitoring_only"]
    for result in profile["evidence"]:
        assert result["indicator"] in brief and result["statement"] in brief, (code,result["id"])
    actual = read(folder,"bilateral_goods.csv")
    assert [(int(r["year"]),number(r["exports_usd"]),number(r["imports_usd"])) for r in actual] == goods[code], code
    relations = {(r["source_id"],r["name"],r["status"]) for r in read(folder,"us_relationships.csv")}
    shown = {(r["source_id"],r["name"],r["status"]) for group in ("relationships","organizations") for r in profile[group]}
    assert shown == {r for r in relations if r[0] not in CONTEXT_SOURCES} and all(name in brief for _,name,_ in relations), code
    blob = snapshot["contributors"]["scopes"][code]
    chart = parse(zlib.decompress(base64.b64decode(blob),wbits=47))["rows"]
    actual = {(r["source_id"],int(r["year"]),r["actor"],number(r["cents"]),int(r["known"]),int(r["records"]))
              for r in read(folder,"us_contributions.csv")}
    assert actual == {(r["source"],r["year"],r["actor"],r["cents"],r["known"],r["records"]) for r in chart}, code
assert len(snapshot["profiles"]) == 250
for code,key,claim,amount,kind in [
        ("PHL","gcdf-63932","annual",484000000,"Receipt"),
        ("KEN","kenya-fy23-2019006_1","fy25",16961859900,"Receipt"),
        ("MOZ","mcc:MOZ:WATER SAN","rural-contracts",822386900,"Receipt"),
        ("PER","ppi-5727-193","cash-at-close",5625000000,"Receipt"),
        ("UGA","ppi-8100-593","development-costs",1116312700,"Financing"),
        ("KEN","jack-ma-kemsa","receipt",None,"In-kind receipt"),
        ("ETH","hilton-splash","paid",200000000,"Financing")]:
    row,=[r for r in claims[code] if (r["case_id"],r["claim_id"])==(key,claim)]
    assert (row["amount_cents"],row["kind"])==(amount,kind) and row["url"].startswith("https://")
print(sum(map(len,claims.values())),"project claims reconciled across both databases, the atlas and all country exports.")
print(f"All 250 country evaluation exports match the archived evaluation review. All 250 briefs match the atlas narratives, agency register and annual contributions. Brief trade exports match the database. "
      f"{benefits} jurisdictions have a U.S.-linked outcome or output, including {undated_only} with undated monitoring only.")

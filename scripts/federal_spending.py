"""Build fiscal-year U.S. disbursements from the pinned federal activity and country files."""

import argparse
import base64
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
import zlib


def read(path, delimiter=","):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream, delimiter=delimiter))


def verified_files(*manifests):
    paths = {}
    sources = [r for manifest in (manifests or ("data/spending_sources.tsv",)) for r in read(manifest, "\t")]
    for source in sources:
        path = Path("data/cache") / source["file_name"]
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != source["sha256"]:
                raise ValueError(f"Spending source checksum mismatch: {path}")
        paths[source["source_id"]] = path
    return paths


def canonical(code):
    return "XKX" if code == "CS-KM" else code


def project_crosswalk(research):
    # MCC's project code precedes the published activity suffix. Country is part of the key.
    projects = {}

    def add(code, prefix, title, key):
        project = projects.setdefault((code, prefix), {"title": title, "keys": []})
        if key not in project["keys"]:
            project["keys"].append(key)

    for r in read(research / "ranked-programs-and-deals.csv"):
        if r["source_id"] == "mcc_project_costs":
            _, country, project = r["project_key"].split(":", 2)
            add(r["iso3"], f"{country}-2750BXCOMD-{project}", r["title"], r["project_key"])
    profiles = read(research / "profile-programs.csv")
    for r in read("research/iati_profile_crosswalk.tsv", "\t"):
        (p,) = [p for p in profiles if p["iso3"] == r["iso3"] and r["program_match"] in p["project_id"]]
        add(r["iso3"], r["iati_id"].removeprefix("US-GOV-18-"), p["title"], p["project_id"])
    return projects


def available_title(name):
    return name.strip().casefold() not in {
        "",
        "na",
        "n/a",
        "not available",
        "unknown",
        "not applicable",
        "unspecified",
        "not reported",
        "null",
        "mcc not applicable",
    } and not re.search(r"redact|withheld", name, re.I)


def packed(obj):
    return base64.b64encode(zlib.compress(json.dumps(obj, separators=(",", ":")).encode(), 9)).decode()


def build(snapshot, research, output):
    paths = verified_files()
    ledger_url = next(row["download_url"] for row in read("data/spending_sources.tsv","\t")
                      if row["source_id"]=="official_activity")
    registry = {c["iso3"] for c in json.loads(snapshot.read_text())["countries"]}
    reported = {}
    for r in read(paths["official_country"]):
        if r["Transaction Type Name"] != "Disbursements":
            continue
        k = (canonical(r["Country Code"]), int(r["Fiscal Year"]))
        if k in reported:
            raise ValueError(f"Duplicate official country and FY: {k}")
        reported[k] = int(r["current_amount"])

    crosswalk = project_crosswalk(research)
    prefixes = defaultdict(list)
    for (code, prefix), project in crosswalk.items():
        prefixes[code].append((prefix, project))
    sums, unnamed, linked = Counter(), Counter(), Counter()
    sector_year = Counter()
    sector_names = {}
    archived_evaluated = {
        (r["iso3"], r["project_key"])
        for r in read(research / "archived-evaluation-reports.csv")
        if r["eligibility"] == "Donor or host evaluation"
    }
    study_paid = Counter()
    activities = defaultdict(dict)
    with paths["official_activity"].open(newline="", encoding="utf-8-sig") as stream:
        rows = csv.reader(stream)
        columns = next(rows)

        def col(name):
            return columns.index(name)

        t, c, y, amount_col = map(
            col, ("Transaction Type Name", "Country Code", "Fiscal Year", "Current Dollar Amount")
        )
        aid, name_col, org, proj = map(
            col, ("Activity ID", "Activity Name", "Managing Agency Acronym", "Activity Project Number")
        )
        sector_id, sector_name = col("US Sector ID"), col("US Sector Name")
        for r in rows:
            if r[t] != "Disbursements":
                continue
            code, year, amount = canonical(r[c]), int(r[y]), int(r[amount_col])
            cell = (code, year)
            sums[cell] += amount
            if code not in registry:
                continue
            sector_year[year, r[sector_id]] += amount
            sector_names[r[sector_id]] = r[sector_name]
            identity, title, agency = r[aid], r[name_col].strip(), r[org]
            keys = []
            if agency == "MCC":
                matches = [
                    (prefix, p)
                    for prefix, p in prefixes[code]
                    if r[proj] == prefix or r[proj].startswith(prefix + "-")
                ]
                if len(matches) > 1:
                    raise ValueError(f"Ambiguous project number: {r[proj]}")
                if matches:
                    prefix, p = matches[0]
                    identity, title, keys = "MCC:" + prefix, p["title"], p["keys"]
                    linked[cell] += amount
                    if any((code, key) in archived_evaluated for key in keys):
                        study_paid[cell] += amount
            if not identity or not available_title(title):
                unnamed[cell] += amount
                continue
            p = activities[code].setdefault(
                identity, {"id": identity, "title": title, "agency": agency, "keys": keys, "years": Counter()}
            )
            if p["title"] != title or p["agency"] != agency:
                raise ValueError(f"Activity identity collision: {code} {identity} {p['title']} / {title}")
            p["years"][year] += amount

    cells = sorted(reported.keys() | sums.keys())
    diffs = [(k, reported.get(k, 0) - sums[k]) for k in cells if sums[k] != reported.get(k, 0)]
    if diffs:
        raise ValueError(f"Country summary differs from the activity ledger: {diffs[:4]}")

    scopes, totals = {}, {}
    for code in sorted(registry):
        years = {year: value for (iso, year), value in reported.items() if iso == code}
        by_year = Counter()
        for p in activities[code].values():
            by_year.update(p["years"])
        audit = {}
        for iso, year in cells:
            if iso != code:
                continue
            k = (code, year)
            assert by_year[year] + unnamed[k] == sums[k]
            audit[year] = {
                "activity": sums[k],
                "unidentified": unnamed[k],
                "matched_mcc": linked[k],
                "archive_studied": study_paid[k],
            }
        scopes[code] = packed(
            {"annual": years, "programs": list(activities[code].values()), "reconciliation": audit}
        )
        directory = Path("artifacts/countries") / code
        directory.mkdir(exist_ok=True,parents=True)
        with (directory / "us_activity_disbursements.csv").open("w",encoding="utf-8",newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(("iso3","fiscal_year","activity_id","activity","managing_agency","current_usd",
                             "project_keys","source_locator","source_url"))
            for p in sorted(activities[code].values(),key=lambda p:p["id"]):
                field = "MCC Activity Project Number prefix" if p["id"].startswith("MCC:") else "Activity ID"
                for year,amount in sorted(p["years"].items()):
                    writer.writerow((code,year,p["id"],p["title"],p["agency"],amount," | ".join(p["keys"]),
                                     field+" "+p["id"].removeprefix("MCC:"),ledger_url))
            for year,row in sorted(audit.items()):
                writer.writerow((code,year,"","Unidentified or withheld activities","",row["unidentified"],"",
                                 "Recipient and fiscal year, balance outside named activities",ledger_url))
        totals[code] = sum(years.values()) if years else None
    payload = {
        "scopes": scopes,
        "totals": totals,
        "years": sorted({y for _, y in reported}),
        "published": "2026-09-02",
        "partialYear": 2026,
    }
    output.write_text(json.dumps(payload, separators=(",", ":")))
    print(
        f"{sum(map(len, activities.values())):,} published activities or matched project groups; "
        f"{len(cells):,} recipient-year cells; largest absolute country-summary vs activity difference "
        f"${max(abs(reported.get(k, 0) - sums[k]) for k in cells):,}."
    )
    with output.with_suffix(".sectors.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["fy", "sector_id", "sector", "current_usd"])
        for (year, sector), value in sorted(sector_year.items()):
            writer.writerow([year, sector, sector_names[sector], value])



if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for arg in ("snapshot", "research", "output"):
        parser.add_argument(arg, type=Path)
    a = parser.parse_args()
    build(a.snapshot, a.research, a.output)

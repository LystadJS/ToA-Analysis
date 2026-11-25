"""Export the cited-program inventory with project-level research sources and a ranked appendix."""

import argparse
import base64
import csv
from hashlib import file_digest
from collections import defaultdict
from decimal import Decimal
import json
from pathlib import Path
import zlib


def decode(bundle):
    return json.loads(zlib.decompress(base64.b64decode(bundle), wbits=47))


def write(path, columns, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def mcc_cash():
    with Path("data/evaluation_sources.tsv").open() as stream:
        source = next(r for r in csv.DictReader(stream, delimiter="\t") if r["source_id"] == "mcc_project_costs")
    path = Path("data/cache", source["file_name"])
    with path.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != source["sha256"]:
            raise ValueError("MCC finance archive checksum mismatch")
    projects = defaultdict(list)
    with path.open(newline="", encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            if row["Fund"] == "Compact" and row["ProjectID"] not in ("", "NA"):
                projects[f"mcc:{row['CountryID']}:{row['ProjectID']}"].append(row)
    return projects, source["download_url"]


def mcc_paid(rows, ranked_cents):
    def amounts(field):
        return [Decimal(row[field].replace(",", "")) for row in rows if row[field] not in ("", "NA")]

    assert round(sum(amounts("Obligation")) * 100) == Decimal(str(ranked_cents))
    paid = amounts("Disbursement")
    years = sorted({row["FY"].strip() for row in rows if row["Disbursement"] not in ("", "NA")})
    sectors = sorted({row["DACName"] for row in rows if row["DACName"] not in ("", "NULL", "NA")})
    return (sum(paid) if paid else "", " to ".join([years[0], years[-1]]) if years else "",
            " | ".join(sectors))


def main(snapshot, output):
    data = json.loads(snapshot.read_text())
    country_names = {r["iso3"]: r["name"] for r in data["countries"]}
    with Path("research/profile_sources.tsv").open() as stream:
        matches = list(csv.DictReader(stream, delimiter="\t"))
    def read_tsv(name):
        with Path("research", name).open() as stream:
            return list(csv.DictReader(stream, delimiter="\t"))

    mcc_projects, mcc_url = mcc_cash()
    spending = read_tsv("verified_spending.tsv")
    findings = read_tsv("reviewed_findings.tsv")
    live_findings = read_tsv("ranked_live_findings.tsv")
    live_keys = {r["project_key"] for r in live_findings}
    profiles, ranked, catalogues, reports, observations = [], [], [], [], []
    payments = []
    for code, profile in data["profiles"].items():
        dossier = decode(data["bundles"][code])
        programs = {r["id"]: r for r in dossier["program"] if r["provider"] == "USA"}
        results = {r["id"]: r for r in dossier["result"] if r["provider"] == "USA"}
        by_program = {}
        for evidence in profile["evidence"]:
            key = results[evidence["id"]]["program_id"]
            by_program.setdefault(key, []).append(evidence)
        for key, evidence in by_program.items():
            source_matches = [m for m in matches if m["iso3"] == code and m["program_match"] in key]
            if len(source_matches) != 1:
                raise ValueError(f"Expected one explicit sector and source mapping for {code}/{key}")
            source = source_matches[0]
            row = programs[key]
            identity = {"iso3": code, "country": country_names[code], "sector": source["sector"],
                        "project_id": key, "title": row["name"]}
            payments.extend({**identity, **{k: v for k, v in payment.items() if k not in ("iso3", "program_match")}}
                for payment in spending if payment["iso3"] == code and payment["program_match"] in key)
            observations.extend({**identity, **{k: v for k, v in f.items() if k not in ("iso3", "program_match")}}
                for f in findings if f["iso3"] == code and f["program_match"] in key)
            profiles.append({
                "iso3": code, "country": country_names[code], "project_id": key,
                "title": row["name"], "sector": source["sector"],
                "atlas_findings": " | ".join(f"{e['indicator']}: {e['statement']}" for e in evidence),
                "atlas_evidence_url": evidence[0]["citation"],
                **{name: source[name] for name in ("finance_url", "outcome_url", "extra_url")},
            })
        review = decode(data["evaluations"][code])
        for p in review["programs"]:
            cash = p["measure"] == "Cumulative confirmed U.S. disbursements for this named Pacific Aid Map activity"
            paid, period, sector, paid_url = "", "", "", ""
            if p["source_id"] == "mcc_project_costs":
                paid, period, sector = mcc_paid(mcc_projects[p["project_key"]], p["amount_cents"])
                paid_url = mcc_url
            elif cash:
                paid, period, paid_url = Decimal(str(p["amount_cents"])) / 100, f"Through {p['year']}", p["citation"]
            ranked.append({"country": country_names[code], **p,
                           "archived_disbursement_usd": paid, "disbursement_period": period,
                           "disbursement_source": paid_url, "reported_dac_sectors": sector,
                           "live_review": "Live evidence recorded; further review open" if p["project_key"] in live_keys else "Pending direct research"})
        catalogues.extend(review["searches"])
        reports.extend(review["reports"])
    assert len(profiles) == len(matches) == len({r["project_id"] for r in profiles})
    assert len(ranked) == len({(r["iso3"], r["project_key"]) for r in ranked})
    assert len(catalogues) == 6 * len(ranked)
    by_key = {row["project_key"]: row for row in ranked if row["project_key"] in live_keys}
    assert len(by_key) == len(live_keys)
    joined_live = [{"iso3": by_key[row["project_key"]]["iso3"],
                    "country": by_key[row["project_key"]]["country"],
                    "title": by_key[row["project_key"]]["title"], **row} for row in live_findings]
    assert len(payments) == len(spending)
    assert len(observations) == len(findings)
    output.mkdir(parents=True, exist_ok=True)
    write(output / "profile-programs.csv", list(profiles[0]), sorted(profiles, key=lambda r: (r["country"], r["sector"], r["title"])))
    write(output / "ranked-programs-and-deals.csv", list(ranked[0]), ranked)
    write(output / "catalogue-search-trail.csv", list(catalogues[0]), catalogues)
    write(output / "archived-evaluation-reports.csv", list(reports[0]), reports)
    write(output / "verified-project-spending.csv", list(payments[0]), payments)
    groups = defaultdict(list)
    for row in profiles:
        groups[row["iso3"], row["country"], row["sector"]].append(row["project_id"])
    sector_rows = []
    for (iso3, country, sector), ids in sorted(groups.items(), key=lambda item: item[0][1:]):
        candidates = [p for p in payments if p["project_id"] in ids and p["project_id"] != "moz-rural"]
        assert len(candidates) == len({p["project_id"] for p in candidates})
        sector_rows.append({"iso3": iso3, "country": country, "sector": sector,
                            "cited_project_records": len(ids),
                            "records_with_full_project_disbursements": len(candidates),
                            "verified_disbursed_subtotal_usd": sum(Decimal(p["usd"]) for p in candidates) if candidates else ""})
    write(output / "country-sector-spending.csv", list(sector_rows[0]), sector_rows)
    write(output / "reviewed-live-findings.csv", list(observations[0]), observations)
    write(output / "ranked-live-findings.csv", list(joined_live[0]), joined_live)
    print(f"{len(profiles)} country-profile program records, {len(ranked)} ranked records, {len(catalogues)} archived searches")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    main(args.snapshot, args.output)

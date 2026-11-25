"""Reconcile MCC IATI disbursements using published project and activity identifiers."""
import argparse
import csv
from collections import defaultdict
from decimal import Decimal
import hashlib
from pathlib import Path
import xml.etree.ElementTree as ET


def read(path, delimiter=","):
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream, delimiter=delimiter))


def transactions(activities, identifier):
    root = activities[identifier]
    if root.get("hierarchy") != "2":
        raise ValueError(f"Expected project hierarchy for {identifier}")
    children = [link.get("ref") for link in root.findall("related-activity") if link.get("type") == "2"]
    if len(children) != len(set(children)):
        raise ValueError(f"Repeated child for {identifier}")
    if children and root.findall("transaction"):
        raise ValueError(f"Both project and activities contain transactions for {identifier}")
    result = []
    for key in children or [identifier]:
        activity = activities[key]
        if children and (activity.get("hierarchy") != "3" or
                         identifier not in {x.get("ref") for x in activity.findall("related-activity") if x.get("type") == "1"}):
            raise ValueError(f"Wrong parent for {key}")
        for tx in activity.findall("transaction"):
            if tx.find("transaction-type").get("code") != "3":
                continue
            value = tx.find("value")
            ref = tx.get("ref")
            if not ref or value.get("currency") != "USD":
                raise ValueError(f"Unexpected transaction identity or currency for {key}/{ref}")
            result.append((ref, tx.find("transaction-date").get("iso-date"), Decimal(value.text)))
    return root.findtext("title/narrative"), result


def monitoring(activities, identifier):
    project = activities[identifier]
    children = [link.get("ref") for link in project.findall("related-activity") if link.get("type") == "2"]
    for key in [identifier] + children:
        for result in activities[key].findall("result"):
            for indicator in result.findall("indicator"):
                baseline = indicator.find("baseline")
                for period in indicator.findall("period"):
                    def attr(tag, attribute):
                        node = period.find(tag)
                        return node.get(attribute, "") if node is not None else ""

                    actual = attr("actual", "value")
                    yield {
                        "iati_result_activity": key, "result_title": result.findtext("title/narrative", ""),
                        "indicator": indicator.findtext("title/narrative", ""),
                        "indicator_description": indicator.findtext("description/narrative", ""),
                        "measure_code": indicator.get("measure", ""),
                        "baseline_year": baseline.get("year", "") if baseline is not None else "",
                        "baseline_as_published": baseline.get("value", "") if baseline is not None else "",
                        "period_start": attr("period-start", "iso-date"), "period_end": attr("period-end", "iso-date"),
                        "target_as_published": attr("target", "value"), "actual_as_published": actual,
                        "actual_reported": actual.strip().upper() not in {"", "NULL", "NA", "N/A", "TBD"},
                    }


def export(cache, output):
    profiles = read(output / "profile-programs.csv")
    ranked = read(output / "ranked-programs-and-deals.csv")
    crosswalk = read(Path("research/iati_profile_crosswalk.tsv"), "\t")
    manifest = {r["iso3"]: r for r in read(Path("research/mcc_iati_manifest.tsv"), "\t")}
    scoped = []
    for row in crosswalk:
        project, = [p for p in profiles if p["iso3"] == row["iso3"] and row["program_match"] in p["project_id"]]
        scoped.append((row["iso3"], project["project_id"], project["sector"], "Country profile", row["iati_id"]))
    for row in ranked:
        if row["source_id"] != "mcc_project_costs":
            continue
        _, code, project = row["project_key"].split(":", 2)
        scoped.append((code, row["project_key"], row["reported_dac_sectors"], "Ranked appendix",
                       f"US-GOV-18-{code}-2750BXCOMD-{project}"))
    indexes = {}
    results = []
    indicators = []
    indicator_coverage = []
    for code, key, sector, scope, identifier in scoped:
        src = manifest[code]
        if code not in indexes:
            payload = (cache / f"{code}.xml").read_bytes()
            if hashlib.sha256(payload).hexdigest() != src["sha256"]:
                raise ValueError(f"IATI snapshot checksum differs for {code}")
            root = ET.fromstring(payload)
            assert root.get("generated-datetime") == src["generated_datetime"]
            records = root.findall("iati-activity")
            indexes[code] = {r.findtext("iati-identifier"): r for r in records}
            assert len(indexes[code]) == len(records)
        title, rows = transactions(indexes[code], identifier)
        measurements = list(monitoring(indexes[code], identifier))
        identity = {"iso3": code, "record_key": key, "record_scope": scope, "sector": sector,
                    "iati_project": identifier, "source_url": src["url"], "source_sha256": src["sha256"]}
        indicators.extend({**identity, **measurement} for measurement in measurements)
        indicator_coverage.append({**identity, "indicator_period_rows": len(measurements),
                                   "rows_with_reported_actual": sum(m["actual_reported"] for m in measurements)})
        dates = sorted(date for _, date, _ in rows)
        results.append({
            "iso3": code, "record_key": key, "record_scope": scope, "sector": sector, "iati_project": identifier,
            "iati_title": title, "net_disbursements_usd": sum(value for _, _, value in rows) if rows else "",
            "first_transaction": dates[0] if dates else "", "last_transaction": dates[-1] if dates else "",
            "transactions": len(rows), "reused_reference_rows": len(rows) - len({ref for ref, _, _ in rows}),
            "same_ref_date_amount_rows": len(rows) - len(set(rows)), "source_url": src["url"], "source_sha256": src["sha256"],
        })
    def write(name, rows):
        with (output / name).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

    write("mcc-iati-project-disbursements.csv",
          sorted(results, key=lambda r: (r["iso3"], r["record_scope"], r["sector"], r["record_key"])))
    profile_counts = defaultdict(int)
    sector_rows = defaultdict(list)
    for row in profiles:
        profile_counts[row["iso3"], row["sector"]] += 1
    for row in results:
        if row["record_scope"] == "Country profile" and row["transactions"]:
            sector_rows[row["iso3"], row["sector"]].append(row)
    summary = []
    for (code, sector), count in sorted(profile_counts.items()):
        rows = sector_rows[code, sector]
        assert len({r["iati_project"] for r in rows}) == len(rows)
        summary.append({"iso3": code, "sector": sector, "cited_projects": count,
                        "iati_projects_with_disbursements": len(rows),
                        "iati_disbursed_subtotal_usd": sum(r["net_disbursements_usd"] for r in rows) if rows else ""})
    write("mcc-iati-country-sector-spending.csv", summary)
    write("mcc-iati-monitoring-indicators.csv", indicators)
    write("mcc-iati-monitoring-coverage.csv", indicator_coverage)

    official = {row["project_id"]: row for row in read(output / "verified-project-spending.csv")}
    comparison = []
    for row in results:
        if row["record_scope"] != "Country profile" or row["record_key"] not in official:
            continue
        match = official[row["record_key"]]
        comparison.append({"iso3": row["iso3"], "project_id": row["record_key"],
                           "published_usd": match["usd"], "iati_usd": row["net_disbursements_usd"],
                           "iati_minus_published_usd": row["net_disbursements_usd"] - Decimal(match["usd"]),
                           "published_scope": match["scope"], "published_url": match["url"],
                           "iati_last_transaction": row["last_transaction"], "iati_url": row["source_url"]})
    write("mcc-iati-closeout-comparison.csv", comparison)
    print(f"{len(results)} exact mappings; {sum(r['transactions'] > 0 for r in results)} with disbursement transactions")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    export(args.cache, args.output)

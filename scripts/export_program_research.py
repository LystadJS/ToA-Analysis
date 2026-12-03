"""Export the cited-program inventory with project-level research sources and a ranked appendix."""

import argparse
import base64
import csv
from hashlib import file_digest
import gzip
from collections import Counter, defaultdict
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


def sector_sources():
    sources = {}
    for name in ("sources.tsv", "relationship_sources.tsv"):
        with Path("data", name).open() as stream:
            sources.update({r["source_id"]: r for r in csv.DictReader(stream, delimiter="\t")})

    def verified(key):
        source = sources[key]
        path = Path("data/cache", source["file_name"])
        with path.open("rb") as stream:
            if file_digest(stream, "sha256").hexdigest() != source["sha256"]:
                raise ValueError(f"{key} archive checksum mismatch")
        return path

    with verified("exim").open(encoding="utf-8-sig", newline="") as stream:
        exim = {r["Unique Identifier"]: r for r in csv.DictReader(stream)
                if r["Decision"] == "Approved" and r["Deal Cancelled"] == "No"}
    with gzip.open(verified("pacific"), "rt", newline="", encoding="utf-8-sig") as stream:
        pacific = defaultdict(list)
        for r in csv.DictReader(stream):
            if (r["Donor"] == "United States" and r["Confirmation status"] == "Confirmed"
                    and r["Spent/Committed"] == "Spent" and r["Transaction Type"].strip() == "Disbursement"):
                pacific[r["2023 Project Identifier"]].append(r)
    return exim, pacific


def sector_label(row, programs, by_locator, exim, pacific):
    source, locator, key = row["source_id"], row["locator"], row["project_key"]
    scheme, labels, code = "", [], ""
    if source == "exim":
        deal, identifier = locator.split(" / ", 1)
        record = exim[identifier]
        assert record["Deal Number"] == deal
        code = record["Primary Export Product NAICS/SIC code"].strip()
        scheme, labels = "EXIM exported product", [record["Product Description"]]
    elif source == "dfc":
        program, = by_locator[source, locator]
        scheme, labels = "DFC NAICS sector", [program["sector"]]
    elif source == "ppi":
        scheme = "World Bank PPI primary sector"
        labels = [programs[identity]["sector"] for identity in locator.split(", ")]
    elif source in {"gates", "ftf", "moz"}:
        scheme, labels = "Atlas source sector", [programs[key]["sector"]]
    elif source == "pacific":
        records = [r for identity in locator.split(", ") for r in pacific[identity]]
        expected = Decimal(str(row["amount_cents"]))
        amounts = [Decimal(r["USD Current - Transaction Value"].replace(",", ""))
                   for r in records if r["USD Current - Transaction Value"] not in {"", "NA"}]
        if amounts and round(sum(amounts) * 100) == expected:
            scheme, labels = "Lowy Pacific Aid Map sector", [r["Lowy Sector"] for r in records]
    return scheme, " | ".join(sorted({x.strip() for x in labels if x and
                                     x.strip().lower() not in {"na", "n/a", "null", "redacted", "unknown"}})), code


def export_exim_deal_rows(ranked, output):
    with Path("data/research_sources.tsv").open(encoding="utf-8") as stream:
        source, = csv.DictReader(stream, delimiter="\t")
    path = Path("data/cache", source["file_name"])
    if not path.is_file():
        return
    with path.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != source["sha256"]:
            raise ValueError("EXIM FY2026 Q3 archive checksum mismatch")

    by_id = {}
    approved = defaultdict(list)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            identifier = row["Unique Identifier"]
            if identifier in by_id:
                raise ValueError(f"Duplicate EXIM authorization identifier: {identifier}")
            by_id[identifier] = row
            if row["Decision"] == "Approved" and row["Deal Cancelled"] == "No":
                approved[row["Deal Number"]].append(row)

    def amount(row):
        return Decimal(row["Disbursed/Shipped Amount"].replace(",", ""))

    audit = []
    groups = defaultdict(list)
    for project in ranked:
        if project["source_id"] != "exim":
            continue
        deal, identifier = project["locator"].split(" / ", 1)
        selected = by_id[identifier]
        assert selected["Deal Number"] == deal
        rows = approved[deal]
        selected_amount = amount(selected)
        deal_amount = sum(map(amount, rows)) if rows else None
        audit.append({
            "project_key": project["project_key"], "country": project["country"],
            "ranked_sector": project["reported_sector"], "deal_number": deal,
            "selected_identifier": identifier, "official_deal_number": selected["Deal Number"],
            "official_decision": selected["Decision"], "official_cancelled": selected["Deal Cancelled"],
            "approved_noncancelled_rows": len(rows),
            "included_identifiers": " ".join(sorted(r["Unique Identifier"] for r in rows)),
            "selected_row_disbursed_or_shipped_usd": selected_amount,
            "sum_of_deal_rows_disbursed_or_shipped_usd": deal_amount,
            "difference_usd": deal_amount - selected_amount if rows else None,
        })
        group = (project["iso3"], project["country"], project["reported_sector"], project["exim_instrument"])
        groups[group].append((selected_amount, deal_amount))

    sector = []
    for (code, country, label, instrument), values in sorted(groups.items()):
        comparable = [(selected, total) for selected, total in values if total is not None]
        selected_total = sum(pair[0] for pair in comparable)
        deal_total = sum(pair[1] for pair in comparable)
        sector.append({
            "iso3": code, "country": country, "ranked_sector": label, "instrument": instrument,
            "ranked_deals": len(values), "comparable_deals": len(comparable),
            "excluded_deals": len(values) - len(comparable),
            "selected_row_subtotal_usd": selected_total if comparable else None,
            "deal_rows_subtotal_usd": deal_total if comparable else None,
            "difference_usd": deal_total - selected_total if comparable else None,
        })

    write(output / "exim-fy26-q3-deal-row-audit.csv", list(audit[0]), audit)
    write(output / "exim-fy26-q3-deal-row-country-sector.csv", list(sector[0]), sector)


def main(snapshot, output):
    data = json.loads(snapshot.read_text())
    country_names = {r["iso3"]: r["name"] for r in data["countries"]}
    with Path("research/profile_sources.tsv").open() as stream:
        matches = list(csv.DictReader(stream, delimiter="\t"))
    def read_tsv(name):
        with Path("research", name).open() as stream:
            return list(csv.DictReader(stream, delimiter="\t"))

    mcc_projects, mcc_url = mcc_cash()
    exim, pacific = sector_sources()
    spending = read_tsv("verified_spending.tsv")
    findings = read_tsv("reviewed_findings.tsv")
    live_findings = read_tsv("ranked_live_findings.tsv")
    live_keys = {r["project_key"] for r in live_findings}
    corrected_sectors = {r["project_key"]: r for r in read_tsv("sector_corrections.tsv")}
    corrections = {r["project_key"]: r for r in read_tsv("recipient_corrections.tsv")}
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
        by_locator = defaultdict(list)
        for program in programs.values():
            by_locator[program["source_id"], program["locator"]].append(program)
        for p in review["programs"]:
            cash = p["measure"] == "Cumulative confirmed U.S. disbursements for this named Pacific Aid Map activity"
            paid, period, sector, paid_url = "", "", "", ""
            if p["source_id"] == "mcc_project_costs":
                paid, period, sector = mcc_paid(mcc_projects[p["project_key"]], p["amount_cents"])
                paid_url = mcc_url
            elif cash:
                paid, period, paid_url = Decimal(str(p["amount_cents"])) / 100, f"Through {p['year']}", p["citation"]
            scheme, labels, sector_code = sector_label(p, programs, by_locator, exim, pacific)
            if sector:
                scheme, labels = "MCC DAC categories", sector
            if not labels:
                labels = "Unclassified in the matched source"
            correction = corrections.get(p["project_key"])
            sector_correction = corrected_sectors.get(p["project_key"])
            exim_record = exim[p["locator"].split(" / ", 1)[1]] if p["source_id"] == "exim" else {}
            ranked.append({"country": country_names[code], **p,
                           "exim_primary_exporter": exim_record.get("Primary Exporter", ""),
                           "exim_primary_lender": exim_record.get("Primary Lender", ""),
                           "exim_instrument": exim_record.get("Program", ""),
                           "exim_disbursed_or_shipped_usd": exim_record.get("Disbursed/Shipped Amount", ""),
                           "verified_other_location": correction["verified_location"] if correction else "",
                           "verified_location_iso3": correction["verified_iso3"] if correction else "",
                           "location_source": correction["source"] if correction else "",
                           "verified_sector": sector_correction["verified_sector"] if sector_correction else "",
                           "sector_correction_source": sector_correction["source"] if sector_correction else "",
                           "sector_scheme": scheme, "reported_sector": labels, "source_sector_code": sector_code,
                           "archived_disbursement_usd": paid, "disbursement_period": period,
                           "disbursement_source": paid_url, "reported_dac_sectors": sector,
                           "live_review": ""})
        catalogues.extend(review["searches"])
        reports.extend(review["reports"])
    assert len(profiles) == len(matches) == len({r["project_id"] for r in profiles})
    assert len(ranked) == len({(r["iso3"], r["project_key"]) for r in ranked})
    key_counts = Counter(row["project_key"] for row in ranked)
    qualified_keys = {
        (row["iso3"], row["project_key"]): f'{row["project_key"]}:{row["iso3"]}'
        for row in ranked if key_counts[row["project_key"]] > 1
    }
    for rows in (ranked, catalogues, reports):
        for row in rows:
            identity = (row["iso3"], row["project_key"])
            row["project_key"] = qualified_keys.get(identity, row["project_key"])
    assert len(ranked) == len({row["project_key"] for row in ranked})
    for row in ranked:
        row["live_review"] = (
            "Live evidence recorded; further review open"
            if row["project_key"] in live_keys else "Pending direct research"
        )
    assert len(catalogues) == 6 * len(ranked)
    assert len(corrections) == sum(bool(r["verified_other_location"]) for r in ranked)
    assert len(corrected_sectors) == sum(bool(r["verified_sector"]) for r in ranked)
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
    ranked_sectors = defaultdict(list)
    for row in ranked:
        code = row["verified_location_iso3"] or row["iso3"]
        scheme = "Verified primary-source product" if row["verified_sector"] else row["sector_scheme"]
        label = row["verified_sector"] or row["reported_sector"]
        key = (code, country_names[code], scheme, label, row["source_id"])
        ranked_sectors[key].append(row)
    closeouts = read_tsv("ranked_verified_spending.tsv")
    assert len(closeouts) == len({r["project_key"] for r in closeouts})
    closeout_by_key = {row["project_key"]: row for row in closeouts}
    sector_coverage = []
    for (code, country, scheme, label, source), rows in sorted(ranked_sectors.items()):
        amounts = [r["archived_disbursement_usd"] for r in rows if r["archived_disbursement_usd"] != ""]
        verified_amounts = [
            Decimal(closeout_by_key[row["project_key"]]["usd"])
            for row in rows if row["project_key"] in closeout_by_key
            and closeout_by_key[row["project_key"]]["measure"] == "Total disbursed"
        ]
        sector_coverage.append({"iso3": code, "country": country, "sector_scheme": scheme,
                                "reported_sector": label, "source_id": source,
                                "ranked_records": len(rows), "records_with_archived_disbursements": len(amounts),
                                "archived_disbursed_subtotal_usd": sum(amounts) if amounts else "",
                                "records_with_verified_closeout_disbursements": len(verified_amounts),
                                "verified_closeout_disbursed_subtotal_usd": sum(verified_amounts) if verified_amounts else ""})
    write(output / "ranked-country-sector-coverage.csv", list(sector_coverage[0]), sector_coverage)
    exim_groups = defaultdict(list)
    for (code, country, scheme, label, source), rows in ranked_sectors.items():
        if source == "exim":
            for row in rows:
                exim_groups[code, country, scheme, label, row["exim_instrument"]].append(row)
    exim_reconciliation = {row["project_key"]: row for row in read_tsv("exim-fy26-q3-reconciliation.tsv")}
    exim_totals = []
    for (code, country, scheme, label, instrument), rows in sorted(exim_groups.items()):
        values = [
            Decimal(row["exim_disbursed_or_shipped_usd"])
            for row in rows if row["exim_disbursed_or_shipped_usd"] != ""
        ]
        changes = []
        for row in rows:
            revision = exim_reconciliation.get(row["project_key"])
            if revision:
                assert row["locator"].split(" / ")[-1] == revision["unique_identifier"]
                prior = Decimal(revision["pinned_disbursed_or_shipped_usd"])
                assert prior == Decimal(row["exim_disbursed_or_shipped_usd"])
                current = Decimal(revision["fy26_q3_disbursed_or_shipped_usd"])
                if current != prior:
                    changes.append(current - prior)
        exim_totals.append({
            "iso3": code, "country": country, "sector_scheme": scheme, "sector": label,
            "instrument": instrument, "ranked_deals": len(rows),
            "deals_with_reported_value": len(values), "deals_with_nonzero_value": sum(bool(value) for value in values),
            "archived_disbursed_or_shipped_usd": sum(values) if values else "",
            "fy26_q3_deals_with_revised_value": len(changes),
            "fy26_q3_change_usd": sum(changes) if values else "",
            "fy26_q3_disbursed_or_shipped_usd": sum(values) + sum(changes) if values else "",
        })
    write(output / "exim-country-sector-disbursed-or-shipped.csv", list(exim_totals[0]), exim_totals)
    export_exim_deal_rows(ranked, output)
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
    finance_observations = []
    for observation in read_tsv("ranked_finance_observations.tsv"):
        project = by_key[observation["project_key"]]
        code = project["verified_location_iso3"] or project["iso3"]
        sector = project["verified_sector"] or project["reported_sector"]
        finance_observations.append({
            "iso3": code, "country": country_names[code], "sector": sector,
            "title": project["title"], **observation,
        })
    finance_observations.sort(key=lambda row: (row["country"], row["sector"], row["project_key"], row["measure"]))
    write(output / "ranked-finance-observations.csv", list(finance_observations[0]), finance_observations)
    ranked_ids = {row["project_key"]: row for row in ranked if row["source_id"] == "mcc_project_costs"}
    closeout_rows = []
    for r in closeouts:
        project = ranked_ids[r["project_key"]]
        closeout_rows.append({**{k: project[k] for k in ("iso3", "country", "title", "reported_sector")}, **r})
    write(output / "ranked-verified-closeout-spending.csv", list(closeout_rows[0]), closeout_rows)
    print(f"{len(profiles)} country-profile program records, {len(ranked)} ranked records, {len(catalogues)} archived searches")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    main(args.snapshot, args.output)

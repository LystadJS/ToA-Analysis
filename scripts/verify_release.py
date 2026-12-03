"""Check an assembled portable release and prepare its public download and notes."""

import argparse
from collections import defaultdict
import csv
from hashlib import file_digest
import io
from pathlib import Path
import shutil
import zipfile


def verify(archive, commit, directory=None):
    with zipfile.ZipFile(archive) as package:
        manifest = {}
        for line in package.read("Release-SHA256SUMS").decode().splitlines():
            checksum, name = line.split("  ", 1)
            if name in manifest:
                raise ValueError(f"Duplicate manifest entry: {name}")
            manifest[name] = checksum
        members = package.namelist()
        if len(set(members)) != len(members) or set(manifest) != set(members) - {"Release-SHA256SUMS"}:
            raise ValueError("Release manifest and ZIP membership differ")
        for name, expected in manifest.items():
            with package.open(name) as stream:
                checksum = file_digest(stream,"sha256").hexdigest()
            if checksum != expected:
                raise ValueError(f"Checksum mismatch: {name}")
        if package.read("Verification.txt").decode().splitlines()[0] != f"Source commit {commit}":
            raise ValueError("Verification log identifies a different source commit")
        def rows(filename):
            with package.open("evaluation-review/" + filename) as stream:
                return list(csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8")))
        claims = rows("project-evidence.csv")
        facilities = rows("china-programs.csv")
        searches = rows("china-searches.csv")
        cases = defaultdict(set)
        for row in claims:
            cases[row["provider"],row["iso3"],row["case_id"]].add(row["kind"])
        paired = [kinds for kinds in cases.values() if "Result" in kinds and kinds & {"Receipt","In-kind receipt"}]
        countries = {r["iso3"] for r in claims}
        note = f"""Open **Trade-over-Aid-Atlas.html** for the offline atlas. Download **Trade-over-Aid-release.zip** for both PostgreSQL backups and SQLite databases, the coverage atlas, the U.S. spending workbook, 250 country briefs, research extracts and source code.

The project register contains **{len(claims):,} sourced claims across {len(cases):,} interventions or sponsor stakes in {len(countries)} jurisdictions**. In {len(paired)} cases, a documented receipt and an observed result can be read together. Other entries identify a financing disclosure, result, or outstanding evidence gap. Periods, payees, currencies, scope and source passages appear with each claim.

- **Mozambique** links rural water construction payments with the Nampula comparison study.
- **Kenya** links geothermal loan tranches to operating results and distinguishes local grant payments, household transfers and in-kind donations.
- **Philippines** links Chinese loan use to irrigated area and the Masinloc asset purchase to electricity generation.
- **Uganda** links borrower drawings for Isimba to the host audit of electricity output. Bujagali identifies private sponsor contributions and generation.
- **Peru and Sri Lanka** distinguish cash paid for port stakes, agreed consideration, and later operating activity.

Each country includes federal activity-level disbursements with a reconciliation to published U.S. totals. The China review covers {len(facilities):,} ranked facilities in {len({r['iso3'] for r in facilities})} jurisdictions with {len(searches):,} catalogue searches. Reviewed host evaluations and unverified search candidates carry distinct labels.

The source records establish particular financing flows and outcomes. A payment can go to an implementing partner, and a plant or port output alone cannot establish its effect on national welfare.

Verified source commit `{commit}`. The ZIP includes a file-by-file SHA-256 manifest and the build and restore log.
"""
        if directory:
            directory.mkdir(parents=True,exist_ok=True)
            with package.open("Trade-over-Aid-Atlas.html") as source, (directory/"Trade-over-Aid-Atlas.html").open("wb") as out:
                shutil.copyfileobj(source,out)
            (directory/"release-notes.md").write_text(note,encoding="utf-8")
        print(note)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive",type=Path)
    cli.add_argument("commit")
    cli.add_argument("--prepare",type=Path)
    args=cli.parse_args()
    verify(args.archive,args.commit,args.prepare)

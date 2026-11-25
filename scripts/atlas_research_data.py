"""Serialize the research exports with their original column order and exact values."""
import csv
import json
from pathlib import Path
import sys


def read_table(path, delimiter):
    with path.open(encoding="utf-8", newline="") as source:
        columns, *rows = csv.reader(source, delimiter=delimiter)
    if any(len(row) != len(columns) for row in rows):
        raise ValueError(f"Inconsistent columns in {path}")
    return {"columns": columns, "rows": rows}


directory = Path(sys.argv[1])
tables = {p.stem: read_table(p, ",") for p in sorted(directory.glob("*.csv"))}
notes = Path(__file__).resolve().parents[1] / "research"
for p in sorted(notes.glob("*.tsv")):
    tables.setdefault(p.stem, read_table(p, "\t"))
json.dump(tables, sys.stdout, ensure_ascii=True)

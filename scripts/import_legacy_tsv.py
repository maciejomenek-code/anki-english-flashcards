#!/usr/bin/env python3
"""Losslessly unpack the legacy Anki text export into an auditable JSON snapshot.

This is deliberately not a canonical-note converter: the export omits note-type
identity, and the legacy note types use different field layouts. Guessing those
layouts would risk assigning examples, definitions, or IPA to the wrong words.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

HEADER_LINES = 3
EXPECTED_COLUMNS = 10  # nine note fields plus the tags column


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Anki tab-separated text export")
    parser.add_argument("output", help="Destination JSON audit snapshot")
    args = parser.parse_args()

    source = Path(args.input)
    destination = Path(args.output)
    try:
        with source.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream, delimiter="\t", quotechar='"', doublequote=True)
            headers = [next(reader, []) for _ in range(HEADER_LINES)]
            records = []
            for row_number, row in enumerate(reader, start=HEADER_LINES + 1):
                if not row or (len(row) == 1 and not row[0]):
                    continue
                if len(row) != EXPECTED_COLUMNS:
                    raise ValueError(
                        f"row {row_number}: expected {EXPECTED_COLUMNS} columns, got {len(row)}"
                    )
                records.append({
                    "source_row": row_number,
                    "legacy_fields": row[:9],
                    "tags": row[9].split(),
                })
    except (OSError, UnicodeError, csv.Error, ValueError, StopIteration) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    snapshot = {
        "format": "anki-text-export-audit-v1",
        "headers": headers,
        "record_count": len(records),
        "records": records,
    }
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Imported {len(records)} legacy notes into {destination}")
    print("No note-type assumptions or vocabulary transformations were applied.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Validate canonical English–Polish vocabulary JSON without third-party packages."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

REQUIRED = ("id", "english", "polish", "definition", "part_of_speech", "ipa")
OPTIONAL = ("examples", "mnemonic", "notes", "source")
ALLOWED = set(REQUIRED) | set(OPTIONAL)


def normalized(value: str) -> str:
    return " ".join(value.casefold().split())


def validate_entry(entry: Any, index: int) -> list[str]:
    errors: list[str] = []
    prefix = f"entry[{index}]"

    if not isinstance(entry, dict):
        return [f"{prefix}: expected an object"]

    unknown = set(entry) - ALLOWED
    if unknown:
        errors.append(f"{prefix}: unknown fields: {', '.join(sorted(unknown))}")

    for field in REQUIRED:
        value = entry.get(field)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{prefix}: required field '{field}' must be a non-empty string")

    for field in ("mnemonic", "notes", "source"):
        if field in entry and not isinstance(entry[field], str):
            errors.append(f"{prefix}: '{field}' must be a string")

    if "examples" in entry:
        examples = entry["examples"]
        if not isinstance(examples, list) or any(
            not isinstance(item, str) or not item.strip() for item in examples
        ):
            errors.append(f"{prefix}: 'examples' must be an array of non-empty strings")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", default="data/vocabulary.json")
    args = parser.parse_args()
    path = Path(args.file)

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        print(f"ERROR: cannot read {path}: {exc}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"ERROR: invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}", file=sys.stderr)
        return 2

    if not isinstance(data, list):
        print("ERROR: top-level JSON value must be an array", file=sys.stderr)
        return 2

    errors: list[str] = []
    ids: dict[str, int] = {}
    english: dict[str, list[tuple[int, str]]] = defaultdict(list)
    polish_to_english: dict[str, set[str]] = defaultdict(set)

    for index, entry in enumerate(data):
        errors.extend(validate_entry(entry, index))
        if not isinstance(entry, dict):
            continue

        entry_id = entry.get("id")
        word = entry.get("english")
        translation = entry.get("polish")

        if isinstance(entry_id, str) and entry_id.strip():
            key = normalized(entry_id)
            if key in ids:
                errors.append(f"entry[{index}]: duplicate id '{entry_id}' (also entry[{ids[key]}])")
            else:
                ids[key] = index

        if isinstance(word, str) and word.strip():
            key = normalized(word)
            part_of_speech = entry.get("part_of_speech", "")
            if isinstance(part_of_speech, str):
                english[key].append((index, normalized(part_of_speech)))

        if isinstance(word, str) and isinstance(translation, str):
            polish_to_english[normalized(translation)].add(word.strip())

    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1

    polish_warnings = [
        (translation, sorted(words))
        for translation, words in polish_to_english.items()
        if len(words) > 1
    ]
    english_warnings = [
        (word, entries)
        for word, entries in english.items()
        if len(entries) > 1
    ]

    print(f"Valid entries: {len(data)}")
    if polish_warnings:
        print(f"Warnings: {len(polish_warnings)} potentially ambiguous Polish prompt(s)")
        for translation, words in sorted(polish_warnings):
            print(f"  - {translation}: {', '.join(words)}")
        print("Review these before generating Polish → English cards.")
    else:
        print("No duplicate Polish prompts detected.")
    if english_warnings:
        print(f"Warnings: {len(english_warnings)} English expression(s) have multiple entries")
        for word, entries in sorted(english_warnings):
            senses = ", ".join(f"entry[{index}] ({pos or 'part of speech missing'})" for index, pos in entries)
            print(f"  - {word}: {senses}")
        print("Check whether these are genuinely distinct senses or accidental duplicates.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

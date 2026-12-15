#!/usr/bin/env python3
"""Fetch dictionary enrichment candidates; never silently treat them as verified.

Uses the public dictionaryapi.dev endpoint. Its first matching definitions are
candidates only: homonyms and sense mismatches must be reviewed against Polish.
"""
from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


API = "https://api.dictionaryapi.dev/api/v2/entries/en/"


def lookup(word: str) -> dict | None:
    url = API + urllib.parse.quote(word, safe="")
    request = urllib.request.Request(url, headers={"User-Agent": "anki-english-flashcards/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = json.load(response)
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError):
        return None
    if not isinstance(payload, list) or not payload:
        return None
    entry = payload[0]
    phonetics = entry.get("phonetics") or []
    ipa = next((p.get("text") for p in phonetics
                if p.get("text") and ("uk" in (p.get("audio") or "").lower()
                                      or "-uk" in (p.get("audio") or "").lower())), None)
    if not ipa:
        ipa = entry.get("phonetic") or next(
            (p.get("text") for p in phonetics if p.get("text")), ""
        )
    meanings = entry.get("meanings") or []
    pos = meanings[0].get("partOfSpeech", "") if meanings else ""
    definitions = []
    for meaning in meanings:
        for item in meaning.get("definitions", [])[:2]:
            definition = item.get("definition", "").strip()
            if definition:
                definitions.append({
                    "part_of_speech": meaning.get("partOfSpeech", ""),
                    "definition": definition,
                })
    return {
        "ipa_candidate": ipa or "",
        "part_of_speech_candidates": sorted({
            m.get("partOfSpeech", "") for m in meanings if m.get("partOfSpeech")
        }),
        "definition_candidates": definitions,
        "dictionary_source": "https://dictionaryapi.dev/",
        "review_required": True,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path, nargs="?",
                        default=Path("data/migration_candidates.json"))
    parser.add_argument("-o", "--output", type=Path,
                        default=Path("data/enrichment_candidates.json"))
    parser.add_argument("--delay", type=float, default=0.15)
    args = parser.parse_args()
    entries = json.loads(args.input.read_text(encoding="utf-8"))
    cache: dict[str, dict | None] = {}
    output = []
    for entry in entries:
        word = entry["english"]
        key = word.casefold()
        if key not in cache:
            cache[key] = lookup(word)
            time.sleep(max(0, args.delay))
        output.append({**entry, "dictionary_candidates": cache[key]})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    found = sum(bool(x["dictionary_candidates"]) for x in output)
    print(f"Dictionary candidates found for {found}/{len(output)} entries.")
    print("All results are marked for manual sense/IPA verification; do not copy them blindly into vocabulary.json.")


if __name__ == "__main__":
    main()

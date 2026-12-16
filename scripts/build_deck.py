#!/usr/bin/env python3
"""Build a clean, single-direction Anki deck from the repository export.

The generated package intentionally contains no review history or scheduling.
It preserves source note content, tags, and embedded media while creating
exactly one English -> Polish card per vocabulary note.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import tempfile
import zipfile
from pathlib import Path

import genanki


MODEL_ID = 2051612161
DECK_ID = 2051612162

FIELDS = [
    "Polish", "English", "Definition", "PartOfSpeech", "IPA",
    "Example1", "Synonym1", "Example2", "Synonym2",
    "Example3", "Synonym3", "Example4",
]

MODEL = genanki.Model(
    MODEL_ID,
    "English to Polish — IPA",
    fields=[{"name": name} for name in FIELDS],
    templates=[{
        "name": "English → Polish",
        "qfmt": '<div class="english">{{English}}</div>',
        "afmt": """
{{FrontSide}}
<hr id="answer">
<div class="polish">{{Polish}}</div>
{{#Definition}}<div class="definition">{{Definition}}</div>{{/Definition}}
{{#PartOfSpeech}}<div class="pos">{{PartOfSpeech}}</div>{{/PartOfSpeech}}
{{#IPA}}<div class="ipa">{{IPA}}</div>{{/IPA}}
{{#Example1}}<div class="example">{{Example1}}</div>{{/Example1}}
{{#Example2}}<div class="example">{{Example2}}</div>{{/Example2}}
{{#Example3}}<div class="example">{{Example3}}</div>{{/Example3}}
{{#Example4}}<div class="example">{{Example4}}</div>{{/Example4}}
{{#Synonym1}}<div class="synonym">{{Synonym1}}</div>{{/Synonym1}}
{{#Synonym2}}<div class="synonym">{{Synonym2}}</div>{{/Synonym2}}
{{#Synonym3}}<div class="synonym">{{Synonym3}}</div>{{/Synonym3}}
""",
    }],
    css="""
.card { font-family: Arial, sans-serif; font-size: 20px; text-align: center; color: #222; background: #fff; }
.english { font-size: 30px; font-weight: 600; }
.polish { font-size: 24px; margin: 18px 0; }
.definition { margin: 12px 0; text-align: left; }
.pos { color: #666; font-style: italic; margin: 8px 0; }
.ipa { font-size: 21px; margin: 14px 0; }
.example, .synonym { font-size: 16px; text-align: left; margin: 10px 0; }
""",
)


def read_export(path: Path):
    raw = path.read_text(encoding="utf-8-sig")
    lines = raw.splitlines(keepends=True)
    directives = []
    data_start = 0
    for line in lines:
        if line.startswith("#"):
            directives.append(line.strip())
            data_start += len(line)
        else:
            break
    tag_column = 9
    for directive in directives:
        if directive.startswith("#tags column:"):
            tag_column = int(directive.split(":", 1)[1]) - 1
    reader = csv.reader(io.StringIO(raw[data_start:]), delimiter="\t", quotechar='"')
    return [row for row in reader if row], tag_column


def extract_media(source_apkg: Path, target_dir: Path) -> list[str]:
    if not source_apkg.exists():
        return []
    media_paths = []
    with zipfile.ZipFile(source_apkg) as package:
        try:
            media_blob = package.read("media")
        except KeyError:
            print("No media index found in source APKG.")
            return []
        try:
            # Recent Anki packages store the media manifest as a Zstandard stream.
            if media_blob.startswith(bytes.fromhex("28b52ffd")):
                import zstandard
                # Some Anki manifests are streaming Zstandard frames without
                # a declared decompressed content size; use stream_reader.
                with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(media_blob)) as reader:
                    media_blob = reader.read()
            mapping = json.loads(media_blob.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError, ImportError) as error:
            raise RuntimeError(f"Could not decode the APKG media manifest: {error}") from error
        for archive_name, filename in mapping.items():
            if Path(filename).name != filename:
                continue
            output = target_dir / filename
            output.write_bytes(package.read(archive_name))
            media_paths.append(str(output))
    return media_paths


def build(export_path: Path, source_apkg: Path, output_path: Path):
    rows, tag_column = read_export(export_path)
    deck = genanki.Deck(DECK_ID, "English — IPA (English to Polish)")
    review_count = 0

    # Export columns: Polish, English, four example/synonym pairs,
    # tags (column 10), and IPA (column 11).
    for index, original in enumerate(rows):
        row = list(original)
        row += [""] * (11 - len(row))
        data = [row[i] for i in range(9)] + [row[10]]
        polish, english = data[0], data[1]
        examples_synonyms = data[2:9]
        ipa = data[9]
        fields = [
            polish, english, "", "", ipa,
            *examples_synonyms,
        ]
        tags = row[tag_column].split() if row[tag_column].strip() else []
        if ipa.startswith("REVIEW REQUIRED"):
            review_count += 1
        note = genanki.Note(
            model=MODEL,
            fields=fields,
            tags=tags,
            guid=genanki.guid_for(index, english, polish),
        )
        deck.add_note(note)

    package = genanki.Package(deck)
    with tempfile.TemporaryDirectory(prefix="anki-ipa-media-") as temp:
        package.media_files = extract_media(source_apkg, Path(temp))
        package.write_to_file(str(output_path))
    return len(rows), review_count


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("English.txt"))
    parser.add_argument("--source-apkg", type=Path, default=Path("English.apkg"))
    parser.add_argument("--output", type=Path, default=Path("English-IPA.apkg"))
    args = parser.parse_args()
    notes, review = build(args.input, args.source_apkg, args.output)
    print(f"Built {args.output}: {notes} notes, one English-to-Polish card per note.")
    print(f"IPA entries requiring review: {review}.")
    print("Review history and scheduling are intentionally not carried over.")


if __name__ == "__main__":
    main()

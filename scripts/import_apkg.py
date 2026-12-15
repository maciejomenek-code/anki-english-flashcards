#!/usr/bin/env python3
"""Extract classic English–Polish entries from an Anki APKG.

The output is an audit/migration queue, not schema-valid vocabulary.json:
dictionary fields are intentionally left blank until verified. The script
preserves source note/card IDs, tags, examples, and mnemonic text.
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.util
import html
import json
import re
import sqlite3
import tempfile
import zipfile
from pathlib import Path


def decompress_anki21b(data: bytes) -> bytes:
    libname = ctypes.util.find_library("zstd")
    if not libname:
        raise RuntimeError("libzstd is required to read collection.anki21b")
    zstd = ctypes.CDLL(libname)
    zstd.ZSTD_decompressBound.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
    zstd.ZSTD_decompressBound.restype = ctypes.c_ulonglong
    zstd.ZSTD_decompress.argtypes = [
        ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t
    ]
    zstd.ZSTD_decompress.restype = ctypes.c_size_t
    src = ctypes.create_string_buffer(data)
    capacity = zstd.ZSTD_decompressBound(src, len(data))
    if capacity <= 0 or capacity > 2_000_000_000:
        raise RuntimeError("Invalid or unsupported Zstandard frame")
    dst = ctypes.create_string_buffer(capacity)
    size = zstd.ZSTD_decompress(dst, capacity, src, len(data))
    if size >= capacity:
        raise RuntimeError("Zstandard decompression failed")
    return dst.raw[:size]


def clean(value: str) -> str:
    value = re.sub(r"<br\s*/?>", " ", value, flags=re.I)
    value = re.sub(r"</div\s*>", " ", value, flags=re.I)
    value = re.sub(r"<[^>]+>", "", value)
    return re.sub(r"\s+", " ", html.unescape(value)).strip()


def fields_for(conn: sqlite3.Connection, ntid: int) -> list[str]:
    return [r[0] for r in conn.execute(
        "SELECT name FROM fields WHERE ntid=? ORDER BY ord", (ntid,)
    )]


def cards_for(conn: sqlite3.Connection, nid: int) -> list[int]:
    return [r[0] for r in conn.execute(
        "SELECT id FROM cards WHERE nid=? ORDER BY ord", (nid,)
    )]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("apkg", type=Path)
    parser.add_argument("-o", "--output", type=Path,
                        default=Path("data/migration_candidates.json"))
    args = parser.parse_args()

    with zipfile.ZipFile(args.apkg) as archive:
        if "collection.anki21b" in archive.namelist():
            db_bytes = decompress_anki21b(archive.read("collection.anki21b"))
        elif "collection.anki2" in archive.namelist():
            db_bytes = archive.read("collection.anki2")
        else:
            raise SystemExit("APKG contains no supported collection database")

    with tempfile.NamedTemporaryFile(suffix=".anki2") as tmp:
        tmp.write(db_bytes)
        tmp.flush()
        conn = sqlite3.connect(tmp.name)
        conn.row_factory = sqlite3.Row

        models = {r["id"]: r["name"] for r in conn.execute(
            "SELECT id,name FROM notetypes"
        )}
        entries: list[dict] = []

        def add(note: sqlite3.Row, mapping: dict[str, str], word: str,
                polish: str, example: str = "", mnemonic: str = "",
                legacy_ipa: str = "") -> None:
            word, polish = clean(word), clean(polish)
            if not word or not polish:
                return
            entries.append({
                "id": f"legacy-{note['id']}-{len(entries) + 1}",
                "english": word,
                "polish": polish,
                "definition": "",
                "part_of_speech": "",
                "ipa": clean(legacy_ipa),
                "examples": [clean(example)] if clean(example) else [],
                "mnemonic": clean(mnemonic),
                "notes": "",
                "source": "legacy APKG; dictionary fields require verification",
                "legacy_note_id": note["id"],
                "legacy_card_ids": legacy_card_ids or [],\n                "legacy_shared_reverse_card_id": shared_reverse_card_id,
                "legacy_note_type": models[note["mid"]],
                "legacy_tags": note["tags"].split(),
                "enrichment_status": "pending",
            })

        for note in conn.execute("SELECT * FROM notes ORDER BY id"):
            model = models.get(note["mid"], "")
            names = fields_for(conn, note["mid"])
            values = note["flds"].split("\x1f")
            row = dict(zip(names, values))
            if model == "English_1_word":
                add(note, row, row.get("English", ""), row.get("Polish", ""),
                    row.get("Use Example", ""), row.get("Mnemonic Help", ""),
                    row.get("IPA", ""))
            elif model in {"English_2_words", "English_3_words", "English_4_words"}:
                for index in range(1, 5):
                    word_key = f"Word {index}"
                    if word_key not in row:
                        continue
                    add(note, row, row[word_key], row.get("Polish", ""),
                        row.get(f"Use Example {index}", ""))
            elif model == "English_difference":
                for index in (1, 2):
                    add(note, row, row.get(f"Word{index}", ""),
                        row.get(f"Def {index}", ""),
                        mnemonic=row.get("Mnemonic Help", ""))

        conn.close()

    # Deterministic IDs per source note/word, independent of global ordering.
    for entry in entries:
        entry["id"] = f"legacy-{entry['legacy_note_id']}-{re.sub(r'[^a-z0-9]+', '-', entry['english'].lower()).strip('-')}"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    print(f"Exported {len(entries)} entries to {args.output}")
    print("Definition, part of speech and IPA remain blank pending dictionary enrichment and sense verification.")


if __name__ == "__main__":
    main()

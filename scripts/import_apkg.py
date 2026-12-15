#!/usr/bin/env python3
"""Extract classic English–Polish entries from an Anki APKG.

Writes an audit queue, not schema-valid vocabulary.json: definitions and parts
of speech remain blank until reviewed. Existing IPA, examples, tags and source
card IDs are retained where a one-to-one mapping exists.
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


def cards_for(conn: sqlite3.Connection, nid: int) -> dict[int, int]:
    return {r["ord"]: r["id"] for r in conn.execute(
        "SELECT id,ord FROM cards WHERE nid=? ORDER BY ord", (nid,)
    )}


def grouped_word_card_ord(index: int) -> int:
    """Map grouped-note word position to its legacy English→Polish card ordinal."""
    if index not in (1, 2, 3, 4):
        raise ValueError("Grouped word index must be between 1 and 4")
    # Legacy grouped templates: ord 0 is the shared reverse card;
    # ord 1 is Word 2, ord 2 is Word 1, then Word 3 and Word 4.
    return {1: 2, 2: 1, 3: 3, 4: 4}[index]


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

        def add(note: sqlite3.Row, word: str, polish: str,
                example: str = "", mnemonic: str = "", ipa: str = "",
                own_card_ids: list[int] | None = None,
                shared_reverse_card_id: int | None = None) -> None:
            word, polish = clean(word), clean(polish)
            if not word or not polish:
                return
            slug = re.sub(r"[^a-z0-9]+", "-", word.lower()).strip("-")
            entries.append({
                "id": f"legacy-{note['id']}-{slug}",
                "english": word,
                "polish": polish,
                "definition": "",
                "part_of_speech": "",
                "ipa": clean(ipa),
                "examples": [clean(example)] if clean(example) else [],
                "mnemonic": clean(mnemonic),
                "notes": "",
                "source": "legacy APKG; definition and POS require verification",
                "legacy_note_id": note["id"],
                "legacy_card_ids": own_card_ids or [],
                "legacy_shared_reverse_card_id": shared_reverse_card_id,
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
                add(note, row.get("English", ""), row.get("Polish", ""),
                    row.get("Use Example", ""), row.get("Mnemonic Help", ""),
                    row.get("IPA", ""), list(cards_for(conn, note["id"]).values()))
            elif model in {"English_2_words", "English_3_words", "English_4_words"}:
                indexes = [i for i in range(1, 5) if f"Word {i}" in row]
                old_cards = cards_for(conn, note["id"])
                for index in indexes:
                    # In these legacy templates card 0 is the shared Polish-to-all
                    # card; the remaining cards are English-to-Polish in reverse
                    # word order. Do not assign the shared card to every new note.
                    card_ord = grouped_word_card_ord(index)
                    own_card = old_cards.get(card_ord)
                    add(note, row[f"Word {index}"], row.get("Polish", ""),
                        row.get(f"Use Example {index}", ""),
                        own_card_ids=[own_card] if own_card is not None else [],
                        shared_reverse_card_id=old_cards.get(0))
            # English_difference is intentionally excluded: it is a comparison
            # activity, not a classic English–Polish vocabulary note.

        conn.close()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    print(f"Exported {len(entries)} classic entries to {args.output}")
    print("Existing IPA was retained; missing definitions/POS/IPA require enrichment and review.")


if __name__ == "__main__":
    main()

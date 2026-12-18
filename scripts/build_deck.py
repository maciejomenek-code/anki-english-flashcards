#!/usr/bin/env python3
"""Build fresh English-to-Polish vocabulary and synonym-comparison decks.

The generated package intentionally contains no review history or scheduling.
It promotes secondary English terms to independent vocabulary notes and adds
one comparison card for each distinct synonym/confusable-word group.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import html
import re
import sqlite3
import tempfile
import zipfile
from pathlib import Path

import genanki
try:
    from .synonym_notes import collect_notes
except ImportError:
    from synonym_notes import collect_notes


MODEL_ID = 2051612161
DECK_ID = 2051612162
DIFFERENCE_MODEL_ID = 2051612163
DIFFERENCE_DECK_ID = 2051612164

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
        "qfmt": '<div class="english">{{tts en_GB:English}}</div><span class="tts-source" style="display:none">{{English}}</span>{{#PartOfSpeech}}<div class="prompt-pos">{{PartOfSpeech}}</div>{{/PartOfSpeech}}',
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
.prompt-pos { color: #666; font-size: 16px; font-style: italic; margin-top: 6px; }
.polish { font-size: 24px; margin: 18px 0; }
.definition { margin: 12px 0; text-align: left; }
.pos { color: #666; font-style: italic; margin: 8px 0; }
.ipa { font-size: 21px; margin: 14px 0; }
.example, .synonym { font-size: 16px; text-align: left; margin: 10px 0; }
""",
)


DIFFERENCE_MODEL = genanki.Model(
    DIFFERENCE_MODEL_ID,
    "What's the difference?",
    fields=[{"name": name} for name in ("Terms", "Definitions", "Distinction", "Examples")],
    templates=[{
        "name": "Compare related words",
        "qfmt": '<div class="prompt">What’s the difference between</div><div class="terms">{{tts en_GB:Terms}}?</div><span class="tts-source" style="display:none">{{Terms}}</span>',
        "afmt": """{{FrontSide}}<hr id="answer">
{{#Definitions}}<div class="definitions">{{Definitions}}</div>{{/Definitions}}
{{#Distinction}}<div class="distinction">{{Distinction}}</div>{{/Distinction}}
{{#Examples}}<div class="examples">{{Examples}}</div>{{/Examples}}""",
    }],
    css="""
.card { font-family: Arial, sans-serif; font-size: 19px; text-align: center; color: #222; background: #fff; }
.prompt { font-size: 20px; margin-bottom: 12px; }
.terms { font-size: 27px; font-weight: 600; }
.definitions, .examples, .distinction { text-align: left; margin: 14px 0; line-height: 1.45; }
.distinction { font-weight: 600; }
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


def _read_varint(data: bytes, offset: int) -> tuple[int, int]:
    value = 0
    shift = 0
    while offset < len(data):
        byte = data[offset]
        offset += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, offset
        shift += 7
        if shift >= 70:
            raise ValueError("Invalid protobuf varint.")
    raise ValueError("Truncated protobuf varint.")


def _protobuf_fields(data: bytes):
    offset = 0
    while offset < len(data):
        tag, offset = _read_varint(data, offset)
        number, wire_type = tag >> 3, tag & 7
        if number == 0:
            raise ValueError("Invalid protobuf field number 0.")
        if wire_type == 0:
            value, offset = _read_varint(data, offset)
        elif wire_type == 1:
            value = data[offset:offset + 8]
            offset += 8
        elif wire_type == 2:
            length, offset = _read_varint(data, offset)
            value = data[offset:offset + length]
            offset += length
            if len(value) != length:
                raise ValueError("Truncated protobuf field.")
        elif wire_type == 5:
            value = data[offset:offset + 4]
            offset += 4
        else:
            raise ValueError(f"Unsupported protobuf wire type {wire_type}.")
        yield number, wire_type, value


def _decode_modern_media_manifest(blob: bytes) -> list[str]:
    # Anki's current MediaEntries protobuf contains repeated MediaEntry
    # messages in field 1. Each MediaEntry stores its filename in field 1.
    filenames = []
    for number, wire_type, entry in _protobuf_fields(blob):
        if number != 1 or wire_type != 2:
            continue
        filename = None
        for field_number, field_wire_type, value in _protobuf_fields(entry):
            if field_number == 1 and field_wire_type == 2:
                filename = value.decode("utf-8")
                break
        if filename is None:
            raise ValueError("MediaEntry is missing its filename.")
        filenames.append(filename)
    return filenames


def _decompress_zstd(blob: bytes) -> bytes:
    if not blob.startswith(bytes.fromhex("28b52ffd")):
        return blob
    import zstandard
    with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(blob)) as reader:
        return reader.read()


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
            modern = "meta" in package.namelist()
            decoded_manifest = _decompress_zstd(media_blob)
            if modern:
                media_items = [(str(index), filename) for index, filename in enumerate(
                    _decode_modern_media_manifest(decoded_manifest)
                )]
            else:
                mapping = json.loads(decoded_manifest.decode("utf-8-sig"))
                # Legacy maps may contain gaps in their numeric archive names.
                media_items = list(mapping.items())
        except (UnicodeDecodeError, json.JSONDecodeError, ImportError, ValueError) as error:
            raise RuntimeError(f"Could not decode the APKG media manifest: {error}") from error

        for archive_name, filename in media_items:
            if not filename or Path(filename).name != filename:
                continue
            try:
                payload = package.read(archive_name)
            except KeyError:
                raise RuntimeError(f"Media manifest references missing archive entry {archive_name!r}.")
            if modern:
                try:
                    payload = _decompress_zstd(payload)
                except ImportError as error:
                    raise RuntimeError("The zstandard package is required to extract modern APKG media.") from error
            output = target_dir / filename
            output.write_bytes(payload)
            media_paths.append(str(output))
    return media_paths


# Irregular or lexicalized forms whose intended headword is not reliably
# recoverable through WordNet's regular morphology rules.
WORDNET_OVERRIDES = {
    "nictitating": "nictitate",
    "trod": "tread",
    "to cock one's head": "cock",
    "fan out": "fan",
    "fend off": "fend",
    "ravager": "ravage",
    "ineffability": "ineffable",
}

MANUAL_LEXICON = {
    "nictitating": ("Relating to the nictitating membrane, a third eyelid that moves across the eye to protect and moisten it.", "adjective"),
    "nape": ("The back of the neck.", "noun"),
    "tread": ("to walk or step on or over something; to press or crush with the feet.", "verb"),
    "grate": ("to make a harsh scraping or rasping sound; to irritate or annoy.", "verb"),
    "peer": ("to look closely or with difficulty, especially because of poor visibility.", "verb"),
    "man o' war": ("a large jellyfish with long stinging tentacles; also, an armed warship.", "noun"),
    "ineffability": ("the quality of being too great or extreme to be expressed in words.", "noun"),
    "unbidden": ("not invited, requested, or expected.", "adjective"),
    "enwreathe": ("to surround or encircle something as if with a wreath.", "verb"),
    "plink": ("to make a short, light, sharp ringing or metallic sound.", "verb"),
    "blushdip": ("a red dye or pigment made from the secretions of certain sea snails; a deep reddish colour.", "noun"),
    "travois": ("a framework dragged over the ground, traditionally by a person or animal, for carrying loads.", "noun"),
    "albeit": ("although; even though.", "conjunction"),
    "cambion": ("in folklore and fantasy, a being conceived from the union of a human and a demon.", "noun"),
    "temple (not building)": ("the relatively flat area on either side of the forehead, between the eye and the ear.", "noun"),
    "shrink (noun)": ("informal term for a psychiatrist or psychotherapist.", "noun"),
    "brick-and-mortar": ("relating to a business that operates from physical premises rather than only online.", "adjective"),
    "aquarius ♒": ("the eleventh sign of the zodiac, represented by the Water-Bearer.", "proper noun"),
    "aries ♈": ("the first sign of the zodiac, represented by the Ram.", "proper noun"),
    "taurus ♉": ("the second sign of the zodiac, represented by the Bull.", "proper noun"),
    "gemini ♊": ("the third sign of the zodiac, represented by the Twins.", "proper noun"),
    "cancer ♋": ("the fourth sign of the zodiac, represented by the Crab.", "proper noun"),
    "leo ♌": ("the fifth sign of the zodiac, represented by the Lion.", "proper noun"),
    "virgo ♍": ("the sixth sign of the zodiac, represented by the Maiden.", "proper noun"),
    "libra ♎": ("the seventh sign of the zodiac, represented by the Scales.", "proper noun"),
    "scorpio ♏": ("the eighth sign of the zodiac, represented by the Scorpion.", "proper noun"),
    "sagittarius ♐": ("the ninth sign of the zodiac, represented by the Archer.", "proper noun"),
    "capricorn ♑": ("the tenth sign of the zodiac, represented by the Sea-Goat.", "proper noun"),
    "pisces ♓": ("the twelfth sign of the zodiac, represented by two fish.", "proper noun"),
    "bireme": ("an ancient galley propelled by two banks of oars on each side.", "noun"),
    "votive offering": ("an object offered to a deity in fulfilment of a vow or as an expression of gratitude.", "noun"),
    "merits and demerits": ("the advantages and disadvantages of something; its good and bad points.", "plural noun"),
    "amicable face": ("a friendly or agreeable facial expression.", "noun phrase"),
    "pulled pork": ("pork cooked slowly until tender and pulled apart into shreds.", "noun"),
    "ornamental plant": ("a plant grown primarily for decoration rather than for food or other practical use.", "noun phrase"),
    "menial job": ("a low-status job involving routine, unskilled, or undignified work.", "noun phrase"),
    "tug of war": ("a contest in which two teams pull opposite ends of a rope; a struggle between opposing sides.", "noun"),
    "times of yore": ("times long ago; the distant past.", "noun phrase"),
    "plethora of (something)": ("an excessive or abundant amount of something.", "noun phrase"),
    "calcified bone": ("bone tissue that has hardened through the deposition of calcium salts.", "noun phrase"),

    # Sense corrections where WordNet's most frequent sense conflicts with the
    # Polish gloss or the usage preserved in the source deck.
    "haggard": ("Looking exhausted and unwell, especially with a thin, drawn face.", "adjective"),
    "droll": ("Amusing in an odd, dry, or whimsical way.", "adjective"),
    "speckled": ("Covered or marked with small spots or specks of a different colour.", "adjective"),
    "dapple": ("To mark with spots or patches of a different shade or colour.", "verb"),
    "stymie": ("To prevent or hinder someone from making progress or achieving something.", "verb"),
    "squat": ("To crouch or sit with the knees bent and the body close to the ground.", "verb, noun"),
    "interspersed": ("Distributed at intervals among other things.", "adjective"),
    "sickly": ("Lacking freshness or flavour; unpleasantly bland or insipid.", "adjective"),
    "adder": ("A small venomous snake, especially the European viper.", "noun"),
    "vagabond": ("A person who wanders from place to place without a settled home or regular work.", "noun"),
    "poised": ("Calm, self-assured, and in control of one's manner.", "adjective"),
    "moor": ("To secure a boat or ship by fastening it to a fixed object or anchor.", "verb"),
    "covert": ("Hidden or concealed; not openly acknowledged or displayed.", "adjective"),
    "ruffled": ("Disordered or untidy, especially with hair, feathers, or clothing disturbed.", "adjective"),
    "frigid": ("Extremely cold; icy.", "adjective"),
    "swathe": ("To wrap or bind something in a long strip of cloth or other material.", "verb"),
    "maroon": ("Of a dark reddish-brown colour.", "adjective"),
    "mildew": ("A thin growth of fungus on damp surfaces, fabrics, or plants.", "noun"),
    "luscious": ("Richly appealing or sensually pleasing; especially attractive in taste, sound, or appearance.", "adjective"),
    "murky": ("Dark, gloomy, or difficult to see through; unclear or obscure.", "adjective"),
    "teeter": ("To move or stand unsteadily, as if about to fall.", "verb"),
    "mendicant": ("A beggar, especially one who lives by asking for alms.", "noun"),
    "portly": ("Somewhat fat or stout in build, especially describing a person.", "adjective"),
    "drool": ("To let saliva run from the mouth; saliva that runs from the mouth.", "noun, verb"),
    "slender": ("Gracefully thin or slight in build; not thick or bulky.", "adjective"),
    "impudence": ("Rude boldness or disrespectful behaviour; cheek.", "noun"),
    "disdain": ("To regard someone or something as unworthy of respect; to look down on with contempt.", "verb"),
    "scorn": ("To treat someone or something with strong contempt or disdain.", "verb"),
    "dapple": ("To mark with spots or patches of a different shade or colour.", "verb"),
    "dappled": ("Marked with spots or patches of a different shade or colour.", "adjective"),
    "itinerant": ("Travelling from place to place, especially for work or as part of a way of life.", "adjective"),
    "hunker down": ("To crouch or settle into a low position, often to take shelter or prepare for difficulty.", "verb"),
    "district attorney": ("A public prosecutor who represents a local government district in the United States.", "noun phrase"),
    "pocket knife": ("A small folding knife designed to be carried in a pocket.", "noun"),
    "bidding": ("An order, command, or request that someone is expected to obey.", "noun"),
    "yelp": ("To give a short, sharp cry, especially from pain, fear, or surprise.", "verb"),
    "chortle": ("A partly suppressed, chuckling laugh.", "noun"),
    "wobble": ("To move unsteadily from side to side or up and down.", "verb"),
    "swerve": ("To turn or change direction suddenly, especially to avoid something.", "verb"),
    "brood": ("To think moodily or anxiously about something for a prolonged time.", "verb"),
    "prattle": ("To talk at length about trivial matters in a foolish or childish way.", "verb"),
    "swathe": ("To wrap or bind something in a long strip of cloth or other material.", "verb"),
}

def lookup_lexical_data(english: str, wordnet):
    """Return a concise English gloss and the POS of its selected sense."""
    plain = html.unescape(re.sub(r"<[^>]*>", " ", english))
    term = " ".join(plain.replace("\u00a0", " ").strip().lower().replace("’", "'").split())
    if term in MANUAL_LEXICON:
        return MANUAL_LEXICON[term]
    lookup = WORDNET_OVERRIDES.get(term, term)
    candidates = [lookup, lookup.replace(" ", "_")]
    # For inflected phrases and compounds, try the lexical head as a fallback.
    cleaned = lookup.replace("(", " ").replace(")", " ").replace("-", " ")
    tokens = [token.strip(".,!?;:'\"") for token in cleaned.split()]
    tokens = [token for token in tokens if token and token not in {"to", "of", "with", "and", "into", "up", "the", "a", "an", "something"}]
    candidates.extend(reversed(tokens))
    synsets = []
    for candidate in candidates:
        synsets = wordnet.synsets(candidate)
        if synsets:
            break
    if not synsets:
        for candidate in candidates[1:]:
            lemma = wordnet.morphy(candidate)
            if lemma:
                synsets = wordnet.synsets(lemma)
            if synsets:
                break
    if not synsets:
        return None

    pos_names = {"n": "noun", "v": "verb", "a": "adjective", "s": "adjective", "r": "adverb"}
    # The POS must describe the selected definition, not every POS in which
    # the spelling occurs. The prompt displays this POS to disambiguate senses.
    selected_pos = pos_names.get(synsets[0].pos(), "")
    # WordNet orders senses by estimated frequency; use its primary gloss.
    definition = synsets[0].definition().strip()
    # NLTK appends usage examples in a "; ; - ..." suffix. Keep the actual
    # lexical gloss, not the corpus example or attribution.
    definition = re.split(r";\s*;\s*-\s*", definition, maxsplit=1)[0].strip(" ;")
    if not definition:
        return None
    return definition[0].upper() + definition[1:], selected_pos


def enrich_rows(rows):
    """Fill Definition and PartOfSpeech from WordNet, preserving source content."""
    try:
        from nltk.corpus import wordnet
        # Trigger a clear error here rather than silently shipping empty fields.
        wordnet.ensure_loaded()
    except LookupError as error:
        raise RuntimeError(
            "WordNet corpus is missing. Run: python -m nltk.downloader wordnet"
        ) from error

    enriched = []
    unresolved = []
    for row in rows:
        padded = list(row) + [""] * max(0, 11 - len(row))
        english = padded[1]
        lexical = lookup_lexical_data(english, wordnet)
        if lexical is None:
            unresolved.append(english)
            enriched.append((padded, "", ""))
            continue
        definition, part_of_speech = lexical
        enriched.append((padded, definition, part_of_speech))

    if unresolved:
        sample = ", ".join(unresolved[:40])
        raise RuntimeError(
            f"No WordNet definition/POS found for {len(unresolved)} entries: {sample}"
        )
    return enriched


def validate_package(package_path: Path, expected_vocabulary: int, expected_comparisons: int):
    """Fail the build unless the APKG is importable and structurally complete."""
    with zipfile.ZipFile(package_path) as package:
        names = set(package.namelist())
        if "collection.anki2" not in names or "media" not in names:
            raise RuntimeError("Generated APKG is missing its collection or media manifest.")
        try:
            media_map = json.loads(package.read("media").decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise RuntimeError(f"Generated APKG has an invalid media manifest: {error}") from error
        missing_media = [archive_name for archive_name in media_map if archive_name not in names]
        if missing_media:
            raise RuntimeError(f"Generated APKG is missing {len(missing_media)} media archive entries.")

        with tempfile.TemporaryDirectory(prefix="anki-ipa-validate-") as temp:
            collection_path = Path(temp) / "collection.anki2"
            collection_path.write_bytes(package.read("collection.anki2"))
            connection = sqlite3.connect(collection_path)
            try:
                notes = connection.execute("SELECT flds FROM notes").fetchall()
                cards = connection.execute("SELECT COUNT(*) FROM cards").fetchone()[0]
                reviews = connection.execute("SELECT COUNT(*) FROM revlog").fetchone()[0]
            finally:
                connection.close()

    expected_total = expected_vocabulary + expected_comparisons
    if len(notes) != expected_total or cards != expected_total:
        raise RuntimeError(
            f"Expected {expected_total} notes and cards; found {len(notes)} notes and {cards} cards."
        )
    if reviews:
        raise RuntimeError(f"Generated clean deck unexpectedly contains {reviews} review-history rows.")

    vocabulary_count = comparison_count = 0
    for (field_string,) in notes:
        fields = field_string.split("\x1f")
        if len(fields) == len(FIELDS):
            vocabulary_count += 1
            if not fields[1].strip() or not fields[0].strip():
                raise RuntimeError("Vocabulary note is missing English or Polish.")
            if not fields[2].strip() or not fields[3].strip() or not fields[4].strip():
                raise RuntimeError(f"Vocabulary note is incomplete: English={fields[1]!r}, definition={bool(fields[2].strip())}, POS={bool(fields[3].strip())}, IPA={bool(fields[4].strip())}.")
            if fields[4].startswith("REVIEW REQUIRED"):
                raise RuntimeError(f"IPA generation failed for vocabulary term {fields[1]!r}.")
        elif len(fields) == 4:
            comparison_count += 1
            if not fields[0].strip() or not fields[1].strip():
                raise RuntimeError("Comparison note is missing terms or definitions.")
        else:
            raise RuntimeError(f"Unexpected note field count: {len(fields)}.")
    if vocabulary_count != expected_vocabulary or comparison_count != expected_comparisons:
        raise RuntimeError(
            f"Expected {expected_vocabulary} vocabulary and {expected_comparisons} comparison notes; "
            f"found {vocabulary_count} and {comparison_count}."
        )
    return len(media_map)

def build(export_path: Path, source_apkg: Path, output_path: Path):
    rows, tag_column = read_export(export_path)
    try:
        from nltk.corpus import wordnet
        wordnet.ensure_loaded()
    except LookupError as error:
        raise RuntimeError(
            "WordNet corpus is missing. Run: python -m nltk.downloader wordnet"
        ) from error

    vocabulary, comparisons = collect_notes(
        rows, lambda term: lookup_lexical_data(term, wordnet)
    )
    deck = genanki.Deck(DECK_ID, "English — IPA (English to Polish)")
    difference_deck = genanki.Deck(
        DIFFERENCE_DECK_ID, "What's the difference? — English synonyms"
    )
    review_count = 0

    for index, item in enumerate(vocabulary):
        examples = item.examples[:4]
        examples += [""] * (4 - len(examples))
        fields = [
            item.polish, item.english, item.definition, item.part_of_speech,
            item.ipa, examples[0], "", examples[1], "", examples[2], "", examples[3],
        ]
        tags = sorted(item.tags)
        if item.ipa.startswith("REVIEW REQUIRED"):
            review_count += 1
        if not item.definition or not item.part_of_speech:
            tags.append("lexical_review_required")
        note = genanki.Note(
            model=MODEL, fields=fields, tags=tags,
            guid=genanki.guid_for("vocabulary", item.english, item.polish),
        )
        deck.add_note(note)

    for index, item in enumerate(comparisons):
        fields = [
            " · ".join(item.terms),
            "<br>".join(item.definitions),
            item.distinction,
            "<br>".join(item.examples),
        ]
        note = genanki.Note(
            model=DIFFERENCE_MODEL, fields=fields,
            tags=["synonym_comparison"],
            guid=genanki.guid_for("difference", *item.terms),
        )
        difference_deck.add_note(note)

    package = genanki.Package([deck, difference_deck])
    with tempfile.TemporaryDirectory(prefix="anki-ipa-media-") as temp:
        package.media_files = extract_media(source_apkg, Path(temp))
        package.write_to_file(str(output_path))
    media_count = validate_package(
        output_path, len(vocabulary), len(comparisons)
    )
    print(
        f"Validated {len(vocabulary)} vocabulary notes/cards and "
        f"{len(comparisons)} comparison notes/cards; 0 review-history rows; "
        f"{media_count} media files."
    )
    return len(vocabulary), review_count


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("English.txt"))
    parser.add_argument("--source-apkg", type=Path, default=Path("English.apkg"))
    parser.add_argument("--output", type=Path, default=Path("English-IPA.apkg"))
    args = parser.parse_args()
    notes, review = build(args.input, args.source_apkg, args.output)
    print(f"Built {args.output}: {notes} vocabulary notes plus comparison notes; one card per note.")
    print(f"IPA entries requiring review: {review}.")
    print("Review history and scheduling are intentionally not carried over.")


if __name__ == "__main__":
    main()

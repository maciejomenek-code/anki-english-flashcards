# English–Polish Anki deck

This repository is the source and build project for the **English** Anki deck.

## Current scope

The first implementation stage supports only classic vocabulary notes:

- one note per English word or expression and its specific meaning;
- required English expression, Polish translation, English definition, part of speech, and IPA;
- optional examples, mnemonic, notes, and source;
- two standard card directions where the prompt is sufficiently unambiguous:
  - English → Polish (recognition);
  - Polish → English (active recall).

Examples and mnemonic help are shown on the **back only**. They must never be used as front-side clues.

There are no synonym-group, relationship, comparison, or other advanced cards in this stage. Related words remain separate entries. Relationship cards are explicitly deferred.

## Source of truth

The canonical vocabulary source will be structured data under `data/`. The generated `.apkg` is a build artifact, not the authoritative editing format.

The existing `English.apkg` is retained unchanged as the migration baseline. No existing scheduling history, tags, or media should be discarded during migration.

## Required fields

See [docs/schema.md](docs/schema.md) and [schema/vocabulary.schema.json](schema/vocabulary.schema.json).

IPA is mandatory for every new/complete entry. Existing entries missing IPA must be reported as incomplete; pronunciation must not be fabricated to make validation pass.

## Validation

Run:

```bash
python3 scripts/validate_vocabulary.py data/vocabulary.json
```

The validator uses only the Python standard library. It checks required fields, field types, duplicate IDs, repeated English expressions, and potentially ambiguous Polish prompts. Ambiguous Polish prompts are warnings because several English words can legitimately share a translation; they require editorial review before reverse cards are generated.

## Anki templates

The first classic note-type field mapping and card templates are in [`anki/note-type.md`](anki/note-type.md) and `anki/templates/`. Both card backs display the English definition, part of speech, and IPA. Fronts contain only the target prompt; examples and mnemonic help are back-only. Template contract tests are in `tests/test_anki_templates.py`.

These are template sources, not yet an APKG migration or build pipeline. Existing notes still need to be migrated and enriched before the templates can be installed into a finished deck.

## Legacy migration and enrichment

Use `scripts/import_apkg.py` to expand the classic note types into individual migration candidates while retaining legacy card IDs, tags, examples, mnemonic text, and existing IPA. Then use `scripts/enrich_dictionary.py` to fetch definition, part-of-speech, and IPA candidates. Dictionary matches require manual sense and pronunciation verification before entering `data/vocabulary.json`. See [`docs/enrichment-workflow.md`](docs/enrichment-workflow.md).

The migration output is intentionally separate from the canonical dataset: incomplete or ambiguous records must not pass as finished vocabulary entries.

## Legacy export audit

The repository's current `English.txt` is an Anki text export with nine note-field columns plus a tags column. It contains multiple legacy note types with different field layouts. The first migration utility therefore creates a lossless audit snapshot rather than guessing which columns represent words, definitions, examples, mnemonic text, or IPA.

Run:

```bash
python3 scripts/import_legacy_tsv.py English.txt data/migration/legacy-import.json
```

The snapshot preserves all nine field values, tags, and source row numbers. It is an intermediate artifact, not canonical vocabulary data. Note-type-aware conversion must use the original APKG's model metadata and note records; the text export alone does not identify each note's model.

## Migration status

The classic APKG importer and dictionary-candidate generator are now present on the feature branch. The importer expands 1,390 classic entries, excludes the three comparison notes, and preserves source note IDs, individual card IDs where there is a one-to-one mapping, tags, examples, and existing IPA in a migration-candidate file. Grouped-note shared reverse-card IDs are retained as audit metadata only. Definitions and parts of speech are not yet populated; IPA coverage remains sparse. Dictionary output is candidate material and requires manual sense and pronunciation verification. A finished scheduling-preserving APKG has not yet been generated.

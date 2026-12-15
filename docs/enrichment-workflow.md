# Migrating and enriching the legacy deck

## Extract legacy entries

Run:

```bash
python scripts/import_apkg.py /path/to/English.apkg
```

This writes `data/migration_candidates.json`. It expands grouped synonym notes into one candidate per English expression, retains the original note IDs, each individual English→Polish card ID, shared reverse-card ID as audit metadata, tags, examples, mnemonic text, and existing IPA, and leaves missing dictionary fields blank.

The importer handles the four classic vocabulary note types:
- `English_1_word`
- `English_2_words`
- `English_3_words`
- `English_4_words`

Grouped-note shared Polish→English card IDs are recorded for audit only and are not assigned to every expanded entry. Individual English→Polish card IDs are mapped by the legacy template ordinal. Other stock Anki note types are not converted into vocabulary records. The source APKG currently yields 1,390 classic entries: 1,164 single-word notes plus 226 entries expanded from grouped synonym notes. Three All three `English_difference` comparison notes are deliberately excluded from this initial classic-only migration.

## Generate dictionary candidates

Run:

```bash
python scripts/enrich_dictionary.py
```

This writes `data/enrichment_candidates.json` using dictionaryapi.dev. It caches one lookup per distinct spelling during the run and provides candidate IPA, grammatical categories, and definitions.

**Dictionary output is not automatically trusted or imported into `data/vocabulary.json`.** The API's first definition may describe a different sense from the Polish translation. Review each entry against its Polish meaning, choose the correct part of speech and definition, and verify IPA. Where the source provides no reliable pronunciation or the sense cannot be matched, leave the record in the review queue.

The endpoint is an English dictionary and does not reliably guarantee British IPA. Prefer an explicitly British transcription when available; otherwise verify against a British dictionary before marking the record complete.

## Completion criteria

A candidate is ready for `data/vocabulary.json` only when:
- English expression and Polish translation represent one clear sense.
- The English definition explains that same sense in plain English.
- Part of speech matches the sense and usage.
- IPA is verified, preferably British English.
- Ambiguous reverse prompts are flagged so the Polish-to-English card can be suppressed.

Do not fill missing IPA with spelling-based guesses. Do not use an example sentence as a substitute for the definition.

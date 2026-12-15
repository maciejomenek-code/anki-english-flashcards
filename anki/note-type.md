# Classic vocabulary note type

This is the Anki template source for the canonical vocabulary schema. Create one note per English expression, sense, and grammatical role.

## Fields and mapping

| Anki field | Canonical JSON key | Required |
|---|---|---|
| `English` | `english` | Yes |
| `Polish` | `polish` | Yes |
| `Definition` | `definition` | Yes |
| `PartOfSpeech` | `part_of_speech` | Yes |
| `IPA` | `ipa` | Yes |
| `Examples` | `examples` | No |
| `Mnemonic` | `mnemonic` | No |

## Card templates

Add two card types in this order:

1. English → Polish: front uses `english-to-polish-front.html`; back uses `english-to-polish-back.html`.
2. Polish → English: front uses `polish-to-english-front.html`; back uses `polish-to-english-back.html`.

Use `style.css` for the styling.

## Display rules

- The front of the English → Polish card contains only `{{English}}`.
- The front of the Polish → English card contains only `{{Polish}}`.
- Both backs show the answer, English definition, part of speech, and IPA.
- Examples and mnemonic are optional and appear only on the back.
- IPA is never shown on either front.
- Do not add a contextual hint to the front to disambiguate a reverse prompt. If a Polish prompt is ambiguous, suspend/suppress that reverse card instead.

These files define the card presentation. The APKG build/migration pipeline still needs to install this note type and populate its fields from the canonical data.

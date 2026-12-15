# Legacy export audit

The current repository export was parsed as quoted tab-separated data, rather than split naively on tabs or line breaks.

| Check | Result |
|---|---:|
| Exported notes | 1,267 |
| Note-field columns | 9 |
| Tag column | 1 |
| Rows with all 10 columns | 1,267 |
| Rows containing an IPA-looking transcription | 14 |
| Rows with at least one tag | 172 |

Non-empty field counts by export position (the ninth field is often unused):

| Field position | Non-empty values |
|---:|---:|
| 1 | 1,267 |
| 2 | 1,267 |
| 3 | 443 |
| 4 | 107 |
| 5 | 76 |
| 6 | 22 |
| 7 | 17 |
| 8 | 4 |
| 9 | 2 |

The export combines several note types with different field layouts. It does not carry the original note-type identifier, so field positions cannot safely be interpreted as the same semantic field across all records. For example, some records use additional word/example slots, while other records place pronunciation or a definition in a different position.

The import utility therefore preserves all fields verbatim in an audit snapshot. The APKG's collection database and note-type models are needed for a reliable note-type-aware conversion and preservation of card IDs, scheduling, and media.

The low IPA coverage is a known migration blocker: IPA is required in the target schema, so entries without verified IPA must remain incomplete rather than receiving guessed transcriptions.

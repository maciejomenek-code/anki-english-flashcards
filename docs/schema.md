# Canonical vocabulary schema

## One note = one English expression + one meaning

Each vocabulary note represents one English word or expression in one specific sense and grammatical role. If a spelling has genuinely different parts of speech or meanings, represent those as separate notes.

### Fields

| Field | Required | Format | Notes |
|---|---|---|---|
| `id` | Yes | Stable string | Internal stable identifier; never derive it from a mutable translation |
| `english` | Yes | String | Word or expression in its learned form |
| `polish` | Yes | String | Natural Polish equivalent(s) for this sense |
| `definition` | Yes | String | Concise English definition that explains the sense |
| `part_of_speech` | Yes | String | E.g. noun, verb, adjective, adverb, phrasal verb, idiom |
| `ipa` | Yes | String | IPA for the recorded pronunciation; shown on the answer side of every generated card |
| `examples` | No | Array of strings | Authentic usage examples; displayed on the back only |
| `mnemonic` | No | String | Optional memory aid; displayed on the back only |
| `notes` | No | String | Additional editorial or usage notes; displayed on the back only |
| `source` | No | String | Origin of the definition/example or where the entry was encountered |

British English is the default pronunciation convention for the deck. A pronunciation variant can be stated in `notes` when needed. IPA must be checked against a reliable pronunciation source; it must not be inferred mechanically from spelling.

## Cards in the first stage

Each note has the two classic directions:

1. **English → Polish**: English expression on the front; Polish translation and IPA on the back.
2. **Polish → English**: Polish translation on the front; English expression and IPA on the back.

IPA is displayed on the answer side of both card directions. It must not appear on the front: showing the pronunciation before recall could reveal the target word or provide an unintended hint. Each generated card therefore displays the entry's IPA after the answer is revealed.

The reverse direction must be suppressed for a note when its Polish prompt is not sufficiently discriminative. Do not solve ambiguity by putting examples, mnemonic hints, long contextual passages, or the target English word on the front. Those fields belong on the back.

A translation shared by multiple English entries is not automatically an error. It is an ambiguity requiring review: retain the entries, but do not generate indistinguishable Polish → English prompts for them until a suitable basic prompt can be agreed. The first stage does not add synonym-comparison cards.

## Synonyms

Synonyms are separate vocabulary notes. No synonym arrays, relationship graph, grouped synonym prompts, or comparison cards are part of the first-stage schema. Relationship functionality is deferred.

## Data example

```json
{
  "id": "disdain-noun-1",
  "english": "disdain",
  "polish": "pogarda, lekceważenie",
  "definition": "The feeling that someone or something is unworthy of respect or consideration.",
  "part_of_speech": "noun",
  "ipa": "/dɪsˈdeɪn/",
  "examples": [
    "She looked at his proposal with disdain."
  ],
  "mnemonic": "",
  "notes": "",
  "source": ""
}
```

This example illustrates the data shape only. It does not imply that a reverse card is safe when other entries share the same Polish prompt.

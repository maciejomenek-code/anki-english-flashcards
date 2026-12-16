"""Canonical vocabulary and synonym-comparison note construction.

The source export stores secondary English terms in synonym columns. This
module promotes those terms to independent vocabulary notes and creates one
comparison note per meaningful source synonym group. It deliberately does not
carry Anki scheduling data: genanki creates fresh notes/cards with no revlog.

Polish glosses are inherited from the source group only when no independent
Polish gloss exists. Such notes are tagged for translation review rather than
silently presenting the inherited gloss as an exact translation.
"""
from __future__ import annotations

import html
import re
import subprocess
from dataclasses import dataclass, field
from typing import Callable, Iterable


SYNONYM_COLUMNS = (3, 5, 7)
EXAMPLE_COLUMNS = (2, 4, 6)

# These three source rows encode a confusable English headword in the example
# column and its Polish gloss in the following column. They are not synonyms.
CONFUSABLE_SECONDARIES = {
    "raucous": ("Ruckus", "Zamieszanie"),
    "droll": ("Drool", "Ślinienie się"),
    "poultry": ("Paltry", "Marny, nieznaczący"),
}

COMPARISON_DISTINCTIONS = {
    frozenset({"gaunt", "haggard", "lanky", "scrawny"}):
        "Gaunt suggests thinness from illness, age, or hardship; haggard describes an exhausted, worn face or appearance; lanky means tall and thin with long limbs; scrawny emphasises being excessively thin or underdeveloped.",
    frozenset({"jeer", "gibe"}):
        "Jeer is the act of mocking or ridiculing someone, often through hostile laughter or shouted remarks. A gibe is a pointed insulting remark or taunt; it can also be used as a verb.",
    frozenset({"deride", "jeer"}):
        "Deride is a general verb meaning to ridicule or treat with contempt. Jeer suggests openly mocking someone, often noisily or by calling out.",
    frozenset({"disdain", "scorn"}):
        "Disdain is the feeling that someone or something is beneath your respect, often with a sense of superiority. Scorn is stronger or more openly expressed contempt, often shown through words or behaviour.",
    frozenset({"revulsion", "abhor"}):
        "Revulsion is the intense feeling of disgust (a noun); to abhor is to feel intense hatred or disgust towards something (a verb).",
    frozenset({"implacable", "intransigent"}):
        "Implacable describes someone who cannot be appeased or persuaded to forgive; intransigent describes someone unwilling to compromise or change position.",
    frozenset({"speckled", "dapple"}):
        "Speckled describes a surface covered with small spots. Dapple refers to a pattern of larger, irregular patches of contrasting colour, or the act of producing that pattern.",
    frozenset({"stymie", "hinder"}):
        "To hinder is to make progress more difficult or slower. To stymie is to block or frustrate progress, often by creating a decisive obstacle.",
    frozenset({"amenable to", "inclined to"}):
        "Amenable to means receptive or willing to agree to a proposal. Inclined to means having a tendency or disposition to do something, whether or not a proposal is involved.",
    frozenset({"bland", "sickly"}):
        "Bland means mild or lacking flavour, interest, or strong character. Sickly suggests an unpleasantly weak, cloying, or unhealthy quality, often in taste or colour.",
    frozenset({"throng", "rabble"}):
        "A throng is simply a large, densely packed crowd. Rabble is a more judgemental term for a disorderly or unruly crowd.",
    frozenset({"impudence", "insolence", "temerity"}):
        "Impudence is shameless boldness or cheek; insolence is disrespectful, often arrogant behaviour towards someone; temerity is reckless boldness in taking a risk or doing something presumptuous.",
    frozenset({"teeter", "totter", "wobble"}):
        "Teeter is to balance precariously, often on the edge of falling; totter is to move with weak, unsteady steps; wobble is to rock or sway unsteadily.",
    frozenset({"furtive", "covert"}):
        "Furtive describes an action done secretly to avoid being noticed. Covert describes something concealed or not openly acknowledged; it need not involve a person trying to act sneakily.",
    frozenset({"swerve", "veer"}):
        "Swerve usually suggests a sudden, sharp change of direction, often to avoid something. Veer means to change course or direction and can be more gradual.",
    frozenset({"pallid", "pallor"}):
        "Pallid is an adjective describing an unusually pale appearance. Pallor is the noun for that paleness.",
    frozenset({"cursory", "superficial"}):
        "Cursory describes an examination or action done quickly and without sufficient attention. Superficial describes something shallow, concerned only with the surface rather than depth or substance.",
    frozenset({"affable", "amiable"}):
        "Affable emphasises being easy and pleasant to talk to. Amiable emphasises a generally friendly, agreeable, good-natured disposition.",
    frozenset({"raucous", "ruckus"}):
        "Raucous is an adjective describing a harsh, rowdy, or unpleasantly loud sound or atmosphere. Ruckus is a noun meaning a noisy disturbance or commotion.",
    frozenset({"droll", "drool"}):
        "Droll is an adjective meaning amusingly odd or dryly funny. Drool is a noun or verb referring to saliva flowing from the mouth.",
    frozenset({"poultry", "paltry"}):
        "Poultry is a noun for domestic birds kept for eggs or meat. Paltry is an adjective meaning disappointingly small, meagre, or insignificant.",
}


def plain_text(value: str) -> str:
    value = html.unescape(value or "")
    value = re.sub(r"<br\s*/?>", " ", value, flags=re.I)
    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"&nbsp;", " ", value, flags=re.I)
    return " ".join(value.split()).strip()


def normalize_term(value: str) -> str:
    return " ".join(plain_text(value).casefold().replace("’", "'").split())


@dataclass
class Vocabulary:
    english: str
    polish: str
    definition: str = ""
    part_of_speech: str = ""
    ipa: str = ""
    examples: list[str] = field(default_factory=list)
    tags: set[str] = field(default_factory=set)
    source: str = "primary"


@dataclass
class Comparison:
    terms: list[str]
    definitions: list[str]
    examples: list[str]
    source_group: str
    distinction: str = ""



def british_ipa(term: str) -> str:
    """Generate British English IPA using eSpeak NG when source IPA is absent."""
    try:
        result = subprocess.run(
            ["espeak-ng", "-q", "--ipa=3", "-v", "en-gb", term],
            check=True, capture_output=True, text=True, timeout=10,
        )
    except (FileNotFoundError, subprocess.SubprocessError):
        return ""
    return " ".join(result.stdout.split()).strip()


def _pad(row: list[str], length: int = 11) -> list[str]:
    return list(row) + [""] * max(0, length - len(row))


def collect_notes(
    rows: Iterable[list[str]],
    lexical_lookup: Callable[[str], tuple[str, str] | None],
) -> tuple[list[Vocabulary], list[Comparison]]:
    """Convert TSV rows to unique vocabulary notes and synonym-group notes.

    Column layout: Polish, English, example/synonym pairs in columns 3–8,
    tags in column 10, and IPA in column 11 (1-based).
    """
    rows = [_pad(row) for row in rows]
    primary_by_term: dict[str, Vocabulary] = {}
    for row in rows:
        term = plain_text(row[1])
        key = normalize_term(term)
        if not key:
            continue
        examples = [plain_text(row[i]) for i in EXAMPLE_COLUMNS if plain_text(row[i])]
        if key in CONFUSABLE_SECONDARIES:
            examples = [
                example for example in examples
                if normalize_term(example) != normalize_term(CONFUSABLE_SECONDARIES[key][0])
            ]
        lexical = lexical_lookup(term)
        definition, pos = lexical if lexical else ("", "")
        if key not in primary_by_term:
            primary_by_term[key] = Vocabulary(
                english=term,
                polish=plain_text(row[0]),
                definition=definition,
                part_of_speech=pos,
                ipa=plain_text(row[10]),
                examples=examples,
                tags=set(row[9].split()),
                source="primary",
            )
        else:
            existing = primary_by_term[key]
            existing.polish = existing.polish or plain_text(row[0])
            existing.definition = existing.definition or definition
            existing.part_of_speech = existing.part_of_speech or pos
            existing.ipa = existing.ipa or plain_text(row[10])
            existing.examples.extend(
                example for example in examples if example not in existing.examples
            )
            existing.tags.update(row[9].split())

    notes = dict(primary_by_term)
    comparisons: list[Comparison] = []
    comparison_keys: set[tuple[str, ...]] = set()

    for row in rows:
        base = plain_text(row[1])
        if not base:
            continue
        group_terms = [base]
        base_key = normalize_term(base)
        if base_key in CONFUSABLE_SECONDARIES:
            secondary, polish_gloss = CONFUSABLE_SECONDARIES[base_key]
            secondary_key = normalize_term(secondary)
            lexical = lexical_lookup(secondary)
            definition, pos = lexical if lexical else ("", "")
            if secondary_key not in notes:
                notes[secondary_key] = Vocabulary(
                    english=secondary,
                    polish=polish_gloss,
                    definition=definition,
                    part_of_speech=pos,
                    ipa=british_ipa(secondary) or "REVIEW REQUIRED — IPA generation unavailable",
                    examples=[],
                    tags=set(row[9].split()) | {"confusable_word"},
                    source="confusable",
                )
            group_terms.append(secondary)
            # The two terms are related by form or sound, not by meaning.
            unique_terms = list(dict.fromkeys(group_terms))
            group_key = tuple(sorted(normalize_term(term) for term in unique_terms))
            if group_key not in comparison_keys:
                comparison_keys.add(group_key)
                definitions = []
                examples = []
                for term in unique_terms:
                    item = notes[normalize_term(term)]
                    definitions.append(f"{term} ({item.part_of_speech or 'part of speech unknown'}): {item.definition or 'Definition required'}")
                    if item.examples:
                        examples.append(f"{term}: {item.examples[0]}")
                comparisons.append(Comparison(
                    terms=unique_terms, definitions=definitions, examples=examples,
                    source_group=base, distinction=COMPARISON_DISTINCTIONS.get(frozenset(group_key), ""),
                ))
            continue

        for synonym_col, example_col in zip(SYNONYM_COLUMNS, EXAMPLE_COLUMNS):
            synonym = plain_text(row[synonym_col])
            if not synonym:
                continue
            key = normalize_term(synonym)
            if not key or key == normalize_term(base):
                continue
            group_terms.append(synonym)
            example = plain_text(row[example_col])
            if key not in notes:
                lexical = lexical_lookup(synonym)
                definition, pos = lexical if lexical else ("", "")
                notes[key] = Vocabulary(
                    english=synonym,
                    polish=plain_text(row[0]),
                    definition=definition,
                    part_of_speech=pos,
                    ipa=british_ipa(synonym) or "REVIEW REQUIRED — IPA generation unavailable",
                    examples=[example] if example else [],
                    tags=set(row[9].split()) | {"synonym_note", "polish_gloss_review"},
                    source="synonym",
                )
            else:
                if example and example not in notes[key].examples:
                    notes[key].examples.append(example)

        unique_terms = list(dict.fromkeys(group_terms))
        if len(unique_terms) < 2:
            continue
        group_key = tuple(sorted(normalize_term(term) for term in unique_terms))
        if group_key in comparison_keys:
            continue
        comparison_keys.add(group_key)
        definitions = []
        examples = []
        for term in unique_terms:
            item = notes[normalize_term(term)]
            definitions.append(f"{term} ({item.part_of_speech or 'part of speech unknown'}): {item.definition or 'Definition required'}")
            if item.examples:
                examples.append(f"{term}: {item.examples[0]}")
        comparisons.append(Comparison(
            terms=unique_terms,
            definitions=definitions,
            examples=examples,
            source_group=base,
            distinction=COMPARISON_DISTINCTIONS.get(frozenset(group_key), ""),
        ))

    return list(notes.values()), comparisons


def comparison_back(comparison: Comparison) -> str:
    """Render a conservative comparison answer without inventing nuance."""
    sections = ["\n".join(comparison.definitions)]
    if comparison.distinction.strip():
        sections.append("Key distinction: " + comparison.distinction.strip())
    if comparison.examples:
        sections.append("Usage:\n" + "\n".join(comparison.examples))
    return "\n\n".join(sections)

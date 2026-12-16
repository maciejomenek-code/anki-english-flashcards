import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from synonym_notes import collect_notes, normalize_term, plain_text, PROMOTED_POLISH, SENSE_POS_OVERRIDES, example_for_term


class SynonymNoteTests(unittest.TestCase):
    def lookup(self, term):
        definitions = {
            "Jeer": ("to mock or ridicule contemptuously.", "verb"),
            "Gibe": ("an insulting or mocking remark.", "noun"),
            "Taunt": ("a remark intended to provoke or humiliate.", "noun"),
        }
        return definitions.get(plain_text(term), ("A test definition.", "noun"))

    def test_promotes_each_synonym_to_its_own_note(self):
        rows = [[
            "Drwić, szydzić", "Jeer", "The crowd jeered.",
            "Gibe", "He made a gibe.", "Taunt", "They taunted him.",
            "", "", "reviewed", "/dʒɪə/",
        ]]
        notes, comparisons = collect_notes(rows, self.lookup)
        by_term = {normalize_term(note.english): note for note in notes}
        self.assertEqual(set(by_term), {"jeer", "gibe", "taunt"})
        self.assertEqual(by_term["gibe"].polish, "Docinka, złośliwa uwaga")
        self.assertEqual(by_term["gibe"].source, "synonym")
        self.assertEqual(by_term["gibe"].definition, "an insulting or mocking remark.")
        self.assertEqual(len(comparisons), 1)
        self.assertEqual(comparisons[0].terms, ["Jeer", "Gibe", "Taunt"])

    def test_example_validator_rejects_placeholder_and_wrong_headword(self):
        self.assertEqual(example_for_term("Disingenuous", "The man was unctuous."), "")
        self.assertEqual(example_for_term("District Attorney", "---"), "")
        self.assertEqual(example_for_term("Swathe", "Swathed in furs, she moved on."), "Swathed in furs, she moved on.")

    def test_example_validator_handles_parenthetical_labels_and_irregular_forms(self):
        self.assertEqual(
            example_for_term("Temple (not building)", "The wound was in his left temple."),
            "The wound was in his left temple.",
        )
        self.assertEqual(
            example_for_term("Forbid", "It was a forbidden desire."),
            "It was a forbidden desire.",
        )
        self.assertEqual(
            example_for_term("Rev up", "I revved up the engine."),
            "I revved up the engine.",
        )

    def test_promoted_synonym_gets_its_own_polish_gloss(self):
        rows = [[
            "Pogarda, wzgarda", "Contempt", "The word contempt appears here.",
            "Disdain", "It was easier to disdain the gesture.", "", "", "", "", "", "/dɪsˈdeɪn/",
        ]]
        notes, _ = collect_notes(rows, self.lookup)
        by_term = {normalize_term(note.english): note for note in notes}
        self.assertEqual(by_term["disdain"].polish, PROMOTED_POLISH["disdain"])
        self.assertNotIn("polish_gloss_review", by_term["disdain"].tags)
        self.assertEqual(by_term["disdain"].part_of_speech, SENSE_POS_OVERRIDES["disdain"])
        self.assertEqual(SENSE_POS_OVERRIDES["plink"], "verb")

    def test_primary_examples_are_not_copied_from_synonym_columns(self):
        rows = [[
            "Podstawowe", "Base", "A base example.",
            "Synonym", "A synonym example.", "", "", "", "", "", "/beɪs/",
        ]]
        notes, _ = collect_notes(rows, self.lookup)
        by_term = {normalize_term(note.english): note for note in notes}
        self.assertEqual(by_term["base"].examples, ["A base example."])
        self.assertEqual(by_term["synonym"].examples, ["A synonym example."])

    def test_unverified_inherited_gloss_remains_flagged(self):
        rows = [[
            "Wspólny gloss", "Base", "", "Unlisted synonym", "", "", "", "", "", "", "/beɪs/",
        ]]
        notes, _ = collect_notes(rows, self.lookup)
        synonym = next(n for n in notes if normalize_term(n.english) == "unlisted synonym")
        self.assertIn("polish_gloss_review", synonym.tags)

    def test_existing_primary_note_is_not_duplicated(self):
        rows = [
            ["Szydzić", "Jeer", "", "Gibe", "", "", "", "", "", "", "/dʒɪə/"],
            ["Docinka", "Gibe", "", "", "", "", "", "", "", "", "/ɡaɪb/"],
        ]
        notes, comparisons = collect_notes(rows, self.lookup)
        self.assertEqual(sum(normalize_term(n.english) == "gibe" for n in notes), 1)
        gibe = next(n for n in notes if normalize_term(n.english) == "gibe")
        self.assertEqual(gibe.polish, "Docinka")
        self.assertEqual(gibe.source, "primary")

    def test_html_is_removed_before_identity_comparison(self):
        self.assertEqual(normalize_term("<div><b>Gibe</b></div>"), "gibe")
        self.assertEqual(plain_text("one<br>two&nbsp;three"), "one two three")


    def test_confusable_source_rows_are_recovered_as_separate_words(self):
        rows = [
            ["Krzykliwy, hałaśliwy", "Raucous", "Ruckus", "Zamieszanie", "", "", "", "", "", "", "/ˈrɔːkəs/"],
            ["Zabawnie", "Droll", "Drool", "Ślinienie się", "", "", "", "", "", "", "/drəʊl/"],
            ["Drób", "Poultry", "Paltry", "Marny, nieznaczący", "", "", "", "", "", "", "/ˈpəʊltri/"],
        ]
        notes, comparisons = collect_notes(rows, self.lookup)
        by_term = {normalize_term(note.english): note for note in notes}
        self.assertEqual(by_term["ruckus"].polish, "Zamieszanie")
        self.assertEqual(by_term["drool"].polish, "Ślinienie się")
        self.assertEqual(by_term["paltry"].polish, "Marny, nieznaczący")
        self.assertNotIn("zamieszanie", by_term)
        self.assertEqual(len(comparisons), 3)
        self.assertTrue(all(len(item.terms) == 2 for item in comparisons))
        droll = next(item for item in comparisons if item.terms == ["Droll", "Drool"])
        self.assertIn("amusingly odd", droll.distinction)


    def test_jeer_and_gibe_get_a_specific_comparison(self):
        rows = [[
            "Drwić, szydzić", "Jeer", "", "Gibe", "", "", "", "", "", "", "/dʒɪə/",
        ]]
        _, comparisons = collect_notes(rows, self.lookup)
        self.assertEqual(len(comparisons), 1)
        self.assertIn("pointed insulting remark", comparisons[0].distinction)


    def test_curated_pair_distinction_applies_inside_larger_group(self):
        rows = [[
            "Pogarda, wzgarda", "Contempt", "", "Disdain", "", "Scorn", "",
            "", "", "", "/kənˈtɛmpt/",
        ]]
        _, comparisons = collect_notes(rows, self.lookup)
        self.assertIn("sense of superiority", comparisons[0].distinction)

    def test_duplicate_synonym_groups_are_deduplicated(self):
        rows = [
            ["Szydzić", "Jeer", "", "Gibe", "", "", "", "", "", "", "/dʒɪə/"],
            ["Szydzić", "Jeer", "", "Gibe", "", "", "", "", "", "", "/dʒɪə/"],
        ]
        notes, comparisons = collect_notes(rows, self.lookup)
        self.assertEqual(len(notes), 2)
        self.assertEqual(len(comparisons), 1)


if __name__ == "__main__":
    unittest.main()

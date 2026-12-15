#!/usr/bin/env python3
"""Regression tests for the legacy grouped-note card ordinal mapping."""
import importlib.util
from pathlib import Path
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "import_apkg.py"
SPEC = importlib.util.spec_from_file_location("import_apkg", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class GroupedCardMappingTests(unittest.TestCase):
    def test_word_positions_map_to_their_own_english_to_polish_cards(self):
        self.assertEqual(
            [MODULE.grouped_word_card_ord(i) for i in range(1, 5)],
            [2, 1, 3, 4],
        )

    def test_shared_reverse_card_is_not_mapped_to_a_word(self):
        self.assertNotIn(0, [MODULE.grouped_word_card_ord(i) for i in range(1, 5)])

    def test_invalid_word_position_is_rejected(self):
        for index in (0, 5, -1):
            with self.subTest(index=index):
                with self.assertRaises(ValueError):
                    MODULE.grouped_word_card_ord(index)


if __name__ == "__main__":
    unittest.main()

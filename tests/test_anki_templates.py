#!/usr/bin/env python3
"""Check that classic Anki templates obey the prompt/answer display contract."""

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "anki" / "templates"


class ClassicTemplateTests(unittest.TestCase):
    def read(self, name: str) -> str:
        return (TEMPLATES / name).read_text(encoding="utf-8")

    def test_fronts_contain_only_their_prompt_field(self):
        self.assertEqual(self.read("english-to-polish-front.html").strip(), "{{English}}")
        self.assertEqual(self.read("polish-to-english-front.html").strip(), "{{Polish}}")

    def test_both_backs_show_definition_pos_and_ipa(self):
        for name in ("english-to-polish-back.html", "polish-to-english-back.html"):
            with self.subTest(template=name):
                template = self.read(name)
                for field in ("{{Definition}}", "{{PartOfSpeech}}", "{{IPA}}"):
                    self.assertIn(field, template)

    def test_optional_learning_aids_are_back_only(self):
        for name in ("english-to-polish-back.html", "polish-to-english-back.html"):
            with self.subTest(template=name):
                template = self.read(name)
                self.assertIn("{{#Examples}}", template)
                self.assertIn("{{#Mnemonic}}", template)

    def test_ipa_and_context_are_absent_from_fronts(self):
        for name in ("english-to-polish-front.html", "polish-to-english-front.html"):
            with self.subTest(template=name):
                template = self.read(name)
                for field in ("IPA", "Definition", "PartOfSpeech", "Examples", "Mnemonic"):
                    self.assertNotIn(field, template)


if __name__ == "__main__":
    unittest.main()

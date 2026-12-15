import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "validate_vocabulary.py"

BASE = {
    "id": "disdain-noun-1",
    "english": "disdain",
    "polish": "pogarda, lekceważenie",
    "definition": "A feeling that something is unworthy of respect.",
    "part_of_speech": "noun",
    "ipa": "/dɪsˈdeɪn/",
}


class ValidatorTests(unittest.TestCase):
    def run_validator(self, data):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "vocabulary.json"
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(SCRIPT), str(path)],
                capture_output=True,
                text=True,
                check=False,
            )

    def test_valid_entry(self):
        result = self.run_validator([BASE])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Valid entries: 1", result.stdout)

    def test_missing_ipa_fails(self):
        entry = dict(BASE)
        del entry["ipa"]
        result = self.run_validator([entry])
        self.assertEqual(result.returncode, 1)
        self.assertIn("ipa", result.stdout)

    def test_duplicate_polish_prompt_warns(self):
        second = dict(BASE, id="scorn-noun-1", english="scorn")
        result = self.run_validator([BASE, second])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("potentially ambiguous Polish prompt", result.stdout)

    def test_duplicate_id_fails(self):
        second = dict(BASE, english="scorn")
        result = self.run_validator([BASE, second])
        self.assertEqual(result.returncode, 1)
        self.assertIn("duplicate id", result.stdout)

    def test_unknown_relationship_field_fails(self):
        entry = dict(BASE, synonyms=["scorn"])
        result = self.run_validator([entry])
        self.assertEqual(result.returncode, 1)
        self.assertIn("unknown fields", result.stdout)


if __name__ == "__main__":
    unittest.main()

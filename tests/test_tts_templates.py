import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_deck import MODEL, DIFFERENCE_MODEL


class TTSTemplateTests(unittest.TestCase):
    def test_vocabulary_front_uses_british_english_tts(self):
        front = MODEL.templates[0]["qfmt"]
        self.assertIn("{{tts en_GB:English}}", front)

    def test_comparison_front_uses_british_english_tts(self):
        front = DIFFERENCE_MODEL.templates[0]["qfmt"]
        self.assertIn("{{tts en_GB:Terms}}", front)


if __name__ == "__main__":
    unittest.main()

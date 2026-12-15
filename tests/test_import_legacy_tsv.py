import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "import_legacy_tsv.py"


class LegacyImportTests(unittest.TestCase):
    def test_preserves_quoted_tabs_newlines_and_tags(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "English.txt"
            output = root / "audit.json"
            with source.open("w", encoding="utf-8", newline="") as stream:
                stream.write("#separator:tab\n#html:true\n#tags column:10\n")
                writer = csv.writer(stream, delimiter="\t", quotechar='"')
                writer.writerow([
                    "pogarda", "scorn", "first line\nsecond line\tcontinued",
                    "", "", "", "", "", "", "leech Reapers_Gale",
                ])

            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(source), str(output)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            snapshot = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(snapshot["record_count"], 1)
            self.assertEqual(
                snapshot["records"][0]["legacy_fields"][2],
                "first line\nsecond line\tcontinued",
            )
            self.assertEqual(snapshot["records"][0]["tags"], ["leech", "Reapers_Gale"])

    def test_rejects_unexpected_column_count(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "bad.txt"
            output = root / "audit.json"
            source.write_text("#1\n#2\n#3\na\tb\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(source), str(output)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("expected 10 columns", result.stderr)


if __name__ == "__main__":
    unittest.main()

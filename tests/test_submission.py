import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa_solver.submission_writer import write_submission, read_submission  # noqa: E402


class TestSubmission(unittest.TestCase):
    def test_roundtrip_and_header(self):
        programs = {"a_1": [["+", 0, 0, 1]], "a_2": []}
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "sub.csv"
            write_submission(str(path), ["a_1", "a_2"], programs)
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(lines[0], "id,program")
            self.assertEqual(read_submission(str(path)), programs)

    def test_mismatched_id_sets_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "sub.csv"
            with self.assertRaises(ValueError):
                write_submission(str(path), ["a_1", "a_2"], {"a_1": []})
            with self.assertRaises(ValueError):
                write_submission(str(path), ["a_1"], {"a_1": [], "extra": []})


if __name__ == "__main__":
    unittest.main()

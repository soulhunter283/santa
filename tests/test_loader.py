import csv
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa_solver.puzzle_loader import load_puzzles, load_one  # noqa: E402


class TestLoader(unittest.TestCase):
    def test_practice_schema(self):
        puzzles = load_puzzles(str(ROOT / "data/input/practice_puzzles.csv"))
        self.assertEqual(len(puzzles), 200)
        p = puzzles["practice_0001"]
        self.assertEqual(p.regs, 48)
        self.assertIsNotNone(p.family)
        self.assertIsNotNone(p.tier)
        # lower_bound column equals the trivial lower bound (need)
        for p in puzzles.values():
            self.assertEqual(p.lower_bound, p.need)

    def test_scored_schema(self):
        puzzles = load_puzzles(str(ROOT / "data/input/puzzles.csv"))
        self.assertEqual(len(puzzles), 1000)
        self.assertEqual(next(iter(puzzles)), "scored_0001")
        self.assertEqual(list(puzzles)[-1], "scored_1000")

    def test_load_one_missing(self):
        with self.assertRaises(KeyError):
            load_one(str(ROOT / "data/input/practice_puzzles.csv"), "nope_0000")

    def test_duplicate_id_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "dup.csv"
            with path.open("w", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(["id", "starting_values", "targets", "value_limit", "registers"])
                w.writerow(["x_1", "[2]", "[4]", 100, 48])
                w.writerow(["x_1", "[2]", "[6]", 100, 48])
            with self.assertRaises(ValueError):
                load_puzzles(str(path))


if __name__ == "__main__":
    unittest.main()

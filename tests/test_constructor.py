import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa_solver import load_one, validate_program  # noqa: E402
from santa_solver.dp_constructor import solve as dp_solve  # noqa: E402


class TestDpConstructor(unittest.TestCase):
    def test_two_three_five_make_thirty(self):
        p = {"start": [2, 3, 5], "targets": [30], "limit": 100000, "regs": 8}
        prog = dp_solve(p)
        self.assertIsNotNone(prog)
        ok, msg = validate_program(p, prog)
        self.assertTrue(ok, msg)
        self.assertLessEqual(len(prog), 3)

    def test_practice_tiny(self):
        puzzle = load_one(str(ROOT / "data/input/practice_puzzles.csv"), "practice_0039")
        prog = dp_solve(puzzle.as_dict())
        self.assertIsNotNone(prog)
        ok, msg = validate_program(puzzle.as_dict(), prog)
        self.assertTrue(ok, msg)
        self.assertLessEqual(len(prog), 10)

    def test_practice_medium(self):
        puzzle = load_one(str(ROOT / "data/input/practice_puzzles.csv"), "practice_0006")
        prog = dp_solve(puzzle.as_dict())
        self.assertIsNotNone(prog)
        ok, msg = validate_program(puzzle.as_dict(), prog)
        self.assertTrue(ok, msg)


@unittest.skipUnless(shutil.which("g++") or shutil.which("c++"),
                     "C++ compiler required for poolc")
class TestPoolcConstructor(unittest.TestCase):
    def test_poolc_tiny(self):
        from santa_solver.pool_constructor import run_poolc, NOTEBOOK_FULL
        puzzle = load_one(str(ROOT / "data/input/practice_puzzles.csv"), "practice_0039")
        prog = run_poolc(puzzle.id, puzzle.as_dict(), NOTEBOOK_FULL, seed=1)
        self.assertIsNotNone(prog)
        ok, msg = validate_program(puzzle.as_dict(), prog)
        self.assertTrue(ok, msg)


if __name__ == "__main__":
    unittest.main()

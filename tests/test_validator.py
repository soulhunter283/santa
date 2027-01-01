import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa_solver.validator import check_program, validate_program, score_submission  # noqa: E402

P = {"start": [2, 3, 5], "targets": [6, 30], "limit": 1000, "regs": 48}


class TestValidator(unittest.TestCase):
    def test_valid_program(self):
        prog = [["*", 0, 1, 3], ["*", 3, 2, 4]]  # 6, then 30
        ok, msg = validate_program(P, prog)
        self.assertTrue(ok, msg)

    def test_undefined_source(self):
        ok, _ = check_program(P, [["+", 5, 0, 3], ["*", 3, 2, 4]])
        self.assertFalse(ok)

    def test_nonpositive_sub(self):
        ok, _ = check_program(P, [["-", 0, 1, 3]])
        self.assertFalse(ok)

    def test_inexact_div(self):
        ok, _ = check_program(P, [["/", 1, 2, 3]])
        self.assertFalse(ok)

    def test_over_limit(self):
        ok, _ = check_program(P, [["*", 2, 2, 3]] * 1 + [["*", 3, 3, 4], ["*", 4, 4, 5]])
        self.assertFalse(ok)

    def test_missing_target(self):
        ok, _ = check_program(P, [["*", 0, 1, 3]])
        self.assertFalse(ok)

    def test_bad_register(self):
        ok, _ = check_program(P, [["+", 0, 1, 48]])
        self.assertFalse(ok)

    def test_too_many_instructions(self):
        ok, _ = check_program(P, [["+", 0, 0, 3]] * 4097)
        self.assertFalse(ok)

    def test_target_already_start_is_covered(self):
        p2 = {"start": [2, 3], "targets": [2, 6], "limit": 100, "regs": 48}
        ok, _ = validate_program(p2, [["*", 0, 1, 2]])
        self.assertTrue(ok)

    def test_score_submission(self):
        with tempfile.TemporaryDirectory() as td:
            pz = Path(td) / "puzzles.csv"
            pz.write_text(
                "id,starting_values,targets,value_limit,registers\n"
                'a_1,"[2, 3]","[6]",1000,48\n')
            sub = Path(td) / "sub.csv"
            sub.write_text("id,program\na_1,\"[[\"\"*\"\",0,1,2]]\"\n")
            result = score_submission(str(sub), str(pz))
            self.assertEqual(result["score"], 1)
            self.assertEqual(result["invalid"], 0)


if __name__ == "__main__":
    unittest.main()

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa_solver.candidate_ranker import rank_candidates, accept_if_shorter  # noqa: E402

P = {"start": [2, 3, 5], "targets": [30], "limit": 100000, "regs": 48}
LONG = [["+", 0, 1, 3], ["*", 3, 1, 4], ["*", 4, 0, 5]]       # 5*3*2=30, 3 instr
SHORT = [["*", 0, 1, 3], ["*", 3, 2, 4]]                       # 30, 2 instr
INVALID = [["-", 0, 1, 3], ["*", 3, 2, 4]]                     # nonpositive sub


class TestCandidateSafety(unittest.TestCase):
    def test_rank_picks_shortest_valid(self):
        name, prog, lengths = rank_candidates(
            P, {"long": LONG, "short": SHORT, "bad": INVALID, "none": None})
        self.assertEqual(name, "short")
        self.assertEqual(prog, SHORT)
        self.assertIsNone(lengths["bad"])
        self.assertIsNone(lengths["none"])

    def test_accept_if_shorter_rejects_invalid_and_longer(self):
        self.assertIs(accept_if_shorter(P, SHORT, INVALID), SHORT)
        self.assertIs(accept_if_shorter(P, SHORT, LONG), SHORT)
        self.assertIs(accept_if_shorter(P, LONG, SHORT), SHORT)
        self.assertIs(accept_if_shorter(P, SHORT, None), SHORT)
        self.assertIs(accept_if_shorter(P, None, SHORT), SHORT)

    def test_rewrite_worker_smoke(self):
        from santa_solver.rewrite_optimizer import run_rewrite
        out = run_rewrite(P, LONG, timeout=30)
        self.assertIsNotNone(out)
        # caller-side contract: rewritten candidate must validate before use
        from santa_solver.validator import validate_program
        ok, msg = validate_program(P, out)
        self.assertTrue(ok, msg)
        self.assertLessEqual(len(out), len(LONG))


if __name__ == "__main__":
    unittest.main()

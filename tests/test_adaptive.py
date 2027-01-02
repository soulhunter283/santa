import sys, unittest
sys.path.insert(0, "src")
from santa_solver import load_puzzles
from santa_solver.adaptive import CandidatePool, decide_arms, fit_arm_stats, program_hash

from santa_solver.portfolio_manager import load_portfolio
P = load_puzzles("data/input/puzzles.csv")
PF = load_portfolio("data/portfolio/scored_portfolio.json.gz")
PD = P["scored_0537"].as_dict()   # start [2], targets [1,4]


def trivial_prog(pd):
    return [list(x) for x in PF["scored_0537"]]


class TestCandidatePool(unittest.TestCase):
    def test_incumbent_preserved_on_invalid(self):
        prog = trivial_prog(PD)
        self.assertIsNotNone(prog)
        pool = CandidatePool("scored_0537", PD, prog, "portfolio")
        bad = [["+", 0, 1, 2]]  # likely undefined/over-range or wrong targets
        rec = pool.add("bogus", bad)
        self.assertEqual(pool.best_len, len(prog))
        self.assertFalse(rec.valid or rec.length == len(prog) and pool.best_source == "bogus")

    def test_duplicate_detected(self):
        prog = trivial_prog(PD)
        pool = CandidatePool("scored_0537", PD, prog)
        rec = pool.add("copy", [list(x) for x in prog])
        self.assertTrue(rec.duplicate)
        self.assertEqual(pool.best_len, len(prog))

    def test_none_candidate_keeps_incumbent(self):
        prog = trivial_prog(PD)
        pool = CandidatePool("scored_0537", PD, prog)
        pool.add("nothing", None)
        self.assertEqual(pool.best_len, len(prog))

    def test_hash_stable(self):
        p1 = [["+", 0, 1, 2]]
        self.assertEqual(program_hash(p1), program_hash([list(x) for x in p1]))


class TestPolicy(unittest.TestCase):
    def test_arm_retired_after_zero_wins(self):
        results = [{"stratum": "high", "arms": {"lns6_s1": {"gain": 0, "seconds": 6.0}}}
                   for _ in range(25)]
        stats = fit_arm_stats(results)
        arms = decide_arms({"overhead": 200, "dup_extra": 0, "dead": 0}, stats)
        self.assertNotIn("lns6_s1", arms)

    def test_near_floor_cheap_only(self):
        arms = decide_arms({"overhead": 1, "dup_extra": 0, "dead": 0}, {})
        self.assertTrue(all(a in ("rewrite_default", "tg5") for a in arms))

    def test_rewrite_first_when_waste(self):
        arms = decide_arms({"overhead": 100, "dup_extra": 3, "dead": 0}, {})
        self.assertEqual(arms[0], "rewrite_default")


if __name__ == "__main__":
    unittest.main()

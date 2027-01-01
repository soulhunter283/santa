import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa_solver.dag import DagBuilder, emit  # noqa: E402
from santa_solver.validator import validate_program  # noqa: E402


def _toy_puzzle(start, targets, limit=10 ** 18):
    return {"start": start, "targets": targets, "limit": limit, "regs": 48}


class TestEmit(unittest.TestCase):
    def test_simple_chain(self):
        p = _toy_puzzle([2, 3, 5], [30])
        b = DagBuilder(p["start"], p["limit"])
        b.add_step("*", 2, 3)     # 6
        b.add_step("*", 6, 5)     # 30
        prog = emit(b, p["targets"], p["start"], 48)
        self.assertIsNotNone(prog)
        ok, msg = validate_program(p, prog)
        self.assertTrue(ok, msg)

    def test_many_live_values_register_pressure(self):
        # Build >48 intermediate values used later; emission must respect
        # 48 registers (rematerializing evicted values if needed).
        p = _toy_puzzle([2, 3], [])
        b = DagBuilder(p["start"], p["limit"])
        vals = [7 + 13 * i for i in range(60)]  # arbitrary intermediates via sums
        # build each vals[i] as (something)*... simpler: repeated +3 from 7? use steps:
        b.add_step("+", 2, 3)      # 5
        b.add_step("*", 5, 5)      # 25
        b.add_step("-", 25, 3)     # 22
        b.add_step("+", 22, 22)    # 44
        targets = []
        cur = 44
        for i in range(55):
            b.add_step("+", cur, 3)
            cur = cur + 3
            if i % 10 == 9:
                targets.append(cur)
        p2 = _toy_puzzle([2, 3], targets)
        prog = emit(b, targets, p2["start"], 48)
        self.assertIsNotNone(prog)
        self.assertTrue(all(0 <= ins[k] < 48 for ins in prog for k in (1, 2, 3)))
        ok, msg = validate_program(p2, prog)
        self.assertTrue(ok, msg)

    def test_evicted_holder_alias_regression(self):
        # Regression: Belady fallthrough must clear the evicted holder,
        # otherwise stale register aliases corrupt operand values.
        # (Found via practice_0002: '-' emitted with swapped operands.)
        p = {"start": [7, 18, 19],
             "targets": [8516318529, 10874959773, 184874317979],
             "limit": 10 ** 18, "regs": 48}
        from santa_solver.dp_constructor import solve
        prog = solve(p)
        self.assertIsNotNone(prog)
        ok, msg = validate_program(p, prog)
        self.assertTrue(ok, msg)


if __name__ == "__main__":
    unittest.main()

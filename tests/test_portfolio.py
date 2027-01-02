import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa_solver.portfolio_manager import (  # noqa: E402
    load_portfolio, save_portfolio, match_portfolio)


class TestPortfolio(unittest.TestCase):
    def test_match_by_id_only(self):
        puzzles = {"a_1": object(), "a_2": object(), "a_3": object()}
        portfolio = {"a_2": [["+", 0, 0, 1]], "zz_9": [["+", 0, 0, 1]]}
        m = match_portfolio(puzzles, portfolio)
        self.assertEqual(set(m.matched), {"a_2"})
        self.assertEqual(m.missing, ["a_1", "a_3"])
        self.assertEqual(m.extra, ["zz_9"])

    def test_json_gz_roundtrip(self):
        programs = {"a_1": [["+", 0, 0, 1]], "a_2": [["*", 0, 1, 2]]}
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "pf.json.gz"
            save_portfolio(programs, str(path))
            loaded = load_portfolio(str(path))
            self.assertEqual(loaded, programs)

    def test_csv_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "pf.csv"
            path.write_text('id,program\na_1,"[[""+"",0,0,1]]"\n')
            loaded = load_portfolio(str(path))
            self.assertEqual(loaded["a_1"], [["+", 0, 0, 1]])


if __name__ == "__main__":
    unittest.main()

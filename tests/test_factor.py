import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa_solver.factor_search import is_prime, factorize, divisors  # noqa: E402


class TestFactor(unittest.TestCase):
    def test_is_prime(self):
        self.assertTrue(is_prime(2))
        self.assertTrue(is_prime(999999937))
        self.assertFalse(is_prime(1))
        self.assertFalse(is_prime(561))  # Carmichael number

    def test_factorize(self):
        self.assertEqual(factorize(360), [2, 2, 2, 3, 3, 5])
        self.assertEqual(factorize(999999937), [999999937])
        n = 1234567891011
        prod = 1
        for f in factorize(n):
            prod *= f
        self.assertEqual(prod, n)

    def test_divisors(self):
        d = divisors(360)
        self.assertEqual(len(d), 24)
        self.assertTrue(all(360 % x == 0 for x in d))
        self.assertEqual(divisors(1), [])


if __name__ == "__main__":
    unittest.main()

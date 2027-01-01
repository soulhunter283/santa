"""Integer factorization for values up to 10^18 (and beyond).

Deterministic Miller-Rabin for < 2^64 + Pollard-Rho with a fixed seed
(reproducible). Used by the DP constructor's factor-pair plans:
a target t = d * e is cheap when both d and e are cheap to build.
"""
import math
import random


def is_prime(n):
    """Deterministic Miller-Rabin for n < 2^64."""
    if n < 2:
        return False
    for p in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37):
        if n % p == 0:
            return n == p
    d = n - 1
    r = 0
    while d % 2 == 0:
        d //= 2
        r += 1
    for a in (2, 325, 9375, 28178, 450775, 9780504, 1795265022):
        if a % n == 0:
            continue
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(r - 1):
            x = x * x % n
            if x == n - 1:
                break
        else:
            return False
    return True


def _pollard(n, rng):
    if n % 2 == 0:
        return 2
    while True:
        x = rng.randrange(2, n)
        y = x
        c = rng.randrange(1, n)
        d = 1
        while d == 1:
            x = (x * x + c) % n
            y = (y * y + c) % n
            y = (y * y + c) % n
            d = math.gcd(abs(x - y), n)
        if d != n:
            return d


def factorize(n, rng=None):
    """Prime factorization of n as a sorted list (with multiplicity)."""
    rng = rng or random.Random(12345)
    out = []

    def rec(m):
        if m == 1:
            return
        if is_prime(m):
            out.append(m)
            return
        d = _pollard(m, rng)
        rec(d)
        rec(m // d)

    if n > 1:
        rec(n)
    return sorted(out)


def divisors(n, cap=2000):
    """All positive divisors of n (unsorted), truncated once count > cap."""
    if n < 2:
        return []
    fac = factorize(n)
    divs = [1]
    i = 0
    while i < len(fac):
        j = i
        e = 0
        while j < len(fac) and fac[j] == fac[i]:
            e += 1
            j += 1
        cur = list(divs)
        p = 1
        for _ in range(e):
            p *= fac[i]
            for d in cur:
                divs.append(d * p)
                if len(divs) > cap:
                    return divs
        i = j
    return divs

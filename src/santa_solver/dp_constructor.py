"""Exact-cost DP constructor (from-scratch, deterministic).

Pool + one-op frontier (F1) search with *exact incremental costs* instead
of poolc's est() heuristic:

  plan(v, depth) finds the cheapest set of new DAG nodes that produces v
  given the current pool, combining, cheapest first:
    - already pooled / one-op (F1) values (cost 0/1)
    - two-op constructions v = u op k with u in F1, k in pool (cost 2)
    - two-helper constructions v = f op g with f, g in F1 (cost 3, depth 3)
    - splits v = q*B +/- r with B in pool/F1 (prefiltered by a cheap est,
      exact recursive costs for the survivors) — depth<=3
    - factor pairs v = d*e from Pollard-Rho factorization (depth>=2)
    - halving v = v//2 + (v - v//2), deduplicated by value — guaranteed
      finite fallback (depth 1)

Global loop (poolc-style): free covers -> best helper (F1 value one op
from the most live targets) -> build the smallest live target with a
depth-3 plan -> repeat. Plans are applied to a shared DAG, so helpers
built for one target are reused by later targets.

Benchmarks (reports/baseline/POOLC_AND_DP_NOTES.md) show this constructor
is roughly on par with poolc on practice puzzles (sometimes better,
sometimes worse), so the pipeline treats it as one candidate among
several and keeps the shortest *validated* program.
"""
import bisect
import math

from .dag import DagBuilder, emit, apply_op
from .factor_search import divisors
from .residual_search import reverse_candidates, f1_step, helper_hits

INF = 10 ** 9
NODE_CAP = 700


class Planner:
    """Exact-cost plan search over a fixed pool (DagBuilder snapshot)."""

    def __init__(self, builder):
        self.b = builder
        self.memo = {}
        self.halve_memo = {}
        self.div_memo = {}
        self._sorted_f1 = None
        self.states = 0          # plan() calls explored (diagnostic)

    # -- primitives ------------------------------------------------------
    def est(self, v):
        if v in self.b.idx:
            return 0.0
        if v in self.b.F1:
            return 1.0
        if v == 1:
            return 1.0
        return 2.0 + math.log2(max(2, v)) / 4.0

    def bstep(self, B):
        """Steps making base B available (empty if already pooled)."""
        if B in self.b.idx:
            return ()
        return (f1_step(self.b, B),)

    def f1_near(self, v):
        """F1 values near useful split-base magnitudes for v."""
        if self._sorted_f1 is None:
            self._sorted_f1 = sorted(self.b.F1.keys())
        arr = self._sorted_f1
        out = set()
        mags = [math.isqrt(v), v // 2, v // 3, v // 10, v // 100, v // 1000, v // 10000]
        if v >= 8:
            mags.append(int(round(v ** (1.0 / 3.0))))
        for m in mags:
            if m < 2:
                continue
            i = bisect.bisect_left(arr, m)
            for j in (i - 2, i - 1, i, i + 1):
                if 0 <= j < len(arr):
                    out.add(arr[j])
        return out

    def _divs(self, v):
        if v not in self.div_memo:
            self.div_memo[v] = divisors(v, cap=300) if v >= 4 else []
        return self.div_memo[v]

    def plan0(self, v):
        b = self.b
        if v in b.idx:
            return (0, ())
        if v in b.F1:
            return (1, (f1_step(b, v),))
        if v == 1 and b.idx:
            a = next(iter(b.idx))
            return (1, (("/", a, a, 1),))
        return (INF, ())

    def halve(self, v):
        """Guaranteed steps to build v (stops at plan0-finite values).

        Steps are deduplicated by result value — concatenating subtree
        step lists without dedup grows exponentially in log2(v).
        """
        if v in self.halve_memo:
            return self.halve_memo[v]
        p0 = self.plan0(v)
        if p0[0] < INF:
            self.halve_memo[v] = p0
            return p0
        a = v // 2
        bb = v - a
        sa, sb = self.halve(a), self.halve(bb)
        ded = {}
        for s in sa[1] + sb[1]:
            ded.setdefault(s[3], s)
        ded[v] = ("+", a, bb, v)
        steps = tuple(ded.values())
        res = (sum(1 for s in steps if s[3] not in self.b.idx), steps)
        self.halve_memo[v] = res
        return res

    def _better(self, best, steps):
        seen = set()
        ded = []
        for s in steps:
            if s[3] not in seen:
                seen.add(s[3])
                ded.append(s)
        c = sum(1 for s in ded if s[3] not in self.b.idx)
        return (c, tuple(ded)) if c < best[0] else best

    # -- main search -----------------------------------------------------
    def plan(self, v, depth):
        self.states += 1
        key = (v, depth)
        if key in self.memo:
            return self.memo[key]
        b = self.b
        best = self.plan0(v)
        if best[0] <= 1 or depth <= 0:
            self.memo[key] = best
            return best
        # two-op via F1 x pool (cost 2 is optimal at this point)
        for k in list(b.idx.keys()):
            done = False
            for u, op, uf in reverse_candidates(v, k):
                if u in b.F1 and 2 <= u <= b.limit and (
                        apply_op(op, u, k) == v or apply_op(op, k, u) == v):
                    best = self._better(best, [f1_step(b, u),
                                                (op, u, k, v) if uf else (op, k, u, v)])
                    done = True
                    break
            if done:
                break
        if v % 2 == 0 and v // 2 in b.F1:
            u = v // 2
            best = self._better(best, [f1_step(b, u), ("+", u, u, v)])
        s = math.isqrt(v)
        if s * s == v and s in b.F1:
            best = self._better(best, [f1_step(b, s), ("*", s, s, v)])
        if best[0] == 2:
            self.memo[key] = best
            return best
        # two-helper F1 x F1 at top depth (cost 3 is optimal here)
        if depth >= 3:
            for f in list(b.F1.keys()):
                cands = [(v - f, "+", True), (v + f, "-", True)]
                if f > v:
                    cands.append((f - v, "-", False))
                if f >= 2 and v % f == 0:
                    cands.append((v // f, "*", True))
                for g, op, gf in cands:
                    if g in b.F1 and g != f and 2 <= g <= b.limit and (
                            apply_op(op, f, g) == v or apply_op(op, g, f) == v):
                        best = self._better(best, [f1_step(b, f), f1_step(b, g),
                                                    (op, g, f, v) if gf else (op, f, g, v)])
                        if best[0] == 3:
                            self.memo[key] = best
                            return best
        # splits v = q*B +/- r
        Bcands = [x for x in b.idx if x >= 2]
        if depth >= 2:
            for d in self._divs(v):
                if d in b.F1 and d not in b.idx:
                    Bcands.append(d)
            Bcands += [x for x in self.f1_near(v) if x not in b.idx]

        def bscore(B):
            if B > v:
                return self.est(B - v)
            q, r = divmod(v, B)
            if q <= 1:
                return 1e18
            sc = self.est(q) + (self.est(r) if r else 0.0)
            r2 = (q + 1) * B - v
            if 0 < r2:
                sc = min(sc, self.est(q + 1) + self.est(r2))
            return sc

        if depth >= 3:
            Bcands = sorted(Bcands, key=bscore)[:6]
        elif depth == 2:
            Bcands = sorted(Bcands, key=bscore)[:10]
        for B in Bcands:
            bs = self.bstep(B)
            if B > v:
                r = B - v
                sr = self.plan(r, depth - 1)
                if sr[0] < INF:
                    best = self._better(best, list(bs) + list(sr[1]) + [("-", B, r, v)])
                continue
            q, r = divmod(v, B)
            if q == 1:
                if r:
                    sr = self.plan(r, depth - 1)
                    if sr[0] < INF:
                        best = self._better(best, list(bs) + list(sr[1]) + [("+", B, r, v)])
                continue
            sq = self.plan(q, depth - 1)
            if sq[0] >= INF:
                continue
            if r == 0:
                best = self._better(best, list(bs) + list(sq[1]) + [("*", B, q, v)])
            else:
                sr = self.plan(r, depth - 1)
                if sr[0] < INF:
                    best = self._better(best, list(bs) + list(sq[1]) + list(sr[1]) +
                                         [("*", B, q, q * B), ("+", q * B, r, v)])
            r2 = (q + 1) * B - v
            if 0 < r2:
                sq1 = self.plan(q + 1, depth - 1)
                sr2 = self.plan(r2, depth - 1)
                if sq1[0] < INF and sr2[0] < INF:
                    bb = q + 1
                    best = self._better(best, list(bs) + list(sq1[1]) + list(sr2[1]) +
                                         [("*", B, bb, bb * B), ("-", bb * B, r2, v)])
            if best[0] == 3:
                self.memo[key] = best
                return best
        # factor pairs (depth>=2), est-prefiltered
        if depth >= 2 and v >= 4:
            fc = []
            for d in self._divs(v):
                if d <= 1 or d * d > v:
                    continue
                fc.append((self.est(d) + self.est(v // d), d))
            fc.sort()
            for _, d in fc[:6]:
                e = v // d
                sd = self.plan(d, depth - 1)
                se = self.plan(e, depth - 1)
                if sd[0] < INF and se[0] < INF:
                    best = self._better(best, list(sd[1]) + list(se[1]) + [("*", d, e, v)])
                    if best[0] == 3:
                        break
        # halving; at depth 1 this is the guaranteed fallback
        if depth >= 1:
            a = v // 2
            bb = v - a
            if depth == 1:
                hv = self.halve(v)
                best = self._better(best, list(hv[1]))
            else:
                sa = self.plan(a, depth - 1)
                sb = self.plan(bb, depth - 1)
                if sa[0] < INF and sb[0] < INF:
                    best = self._better(best, list(sa[1]) + list(sb[1]) + [("+", a, bb, v)])
        self.memo[key] = best
        return best


def construct(puzzle, depth=3):
    """Build a DAG covering all targets of puzzle dict `puzzle`.

    Raises RuntimeError if the node cap is exceeded (caller should treat
    the DP candidate as unavailable and fall back to other constructors).
    """
    b = DagBuilder(puzzle["start"], puzzle["limit"], puzzle.get("regs", 48))
    live = {t for t in puzzle["targets"] if t not in b.idx}
    guard = 0
    while live:
        guard += 1
        if guard > 10000 or len(b.nodes) > NODE_CAP:
            raise RuntimeError("DP constructor loop/node guard")
        changed = False
        for t in list(live):
            if t in b.idx:
                live.discard(t)
                changed = True
            elif t in b.F1:
                op, ia, ib = b.F1[t]
                b._add(op, ia, ib, t)
                live.discard(t)
                changed = True
        if changed:
            continue
        hits = helper_hits(b, live)
        if hits:
            u = max(hits, key=lambda x: (len(hits[x]), -x))
            op, ia, ib = b.F1[u]
            b._add(op, ia, ib, u)
            continue
        t = min(live)
        pl = Planner(b)
        plan = pl.plan(t, depth)
        if plan[0] >= INF:
            plan = pl.halve(t)
        for op, av, bv, rv in plan[1]:
            b.add_step(op, av, bv)
        live = {x for x in live if x not in b.idx}
    return b


def solve(puzzle):
    """Construct a program for puzzle dict; None if emission fails."""
    b = construct(puzzle)
    return emit(b, puzzle["targets"], puzzle["start"], puzzle.get("regs", 48))

# Phase 3 — Bottleneck Analysis (all conclusions from recorded measurements)

Sources: full-practice checkpoint (200 puzzles, per-stage lengths/times),
Phase 1/2 reruns this sprint, `POOLC_STATS` + DP node-vs-emit measurements
on 6 puzzles, scored subset evaluations. No new algorithms were added
in this phase.

## A. Correctness bottlenecks — none observed
- Practice: 200/200 valid; every recorded candidate (3× poolc + DP) had a
  valid program on all 200 (0 missing/invalid in checkpoint).
- Scored from scratch (Phase 2, first 50): 50/50 valid, independently
  re-validated; 0 failures to classify. Earlier first-10: 10/10 valid.
- Known guarded edge cases (not triggered as failures): `relink2` can raise
  (caught), LNS can emit no candidate (incumbent preserved).

## B. Construction-quality bottleneck — PRIMARY (by overhead share)
Practice overhead over lower bound = 29,420 instructions, distributed:

| family | n | overhead | share | ratio to LB |
|---|---:|---:|---:|---:|
| independent | 45 | 11,411 | 38.8% | 9.73× |
| mixed | 48 | 8,924 | 30.3% | 7.58× |
| shared | 51 | 5,845 | 19.9% | 5.09× |
| multiplicative | 40 | 3,226 | 11.0% | 3.78× |
| tiny | 16 | 14 | 0.0% | 1.39× |

- The two worst families (`independent`, `mixed`) hold **69% of all overhead**.
- Worst puzzles (practice_0055: 410 vs need≈30; practice_0018: 408) are
  constructor-bound: all optimizers gain **0** on them (see C).
- Constructor wins (strict, of 200): poolc_notebook 56, poolc_s7 55,
  poolc_w2hub 30, DP 8, ties 51. Best-of-4 gains only −1.77% over a
  single poolc config (35,092 vs 35,723) — the constructors make
  *correlated* mistakes (all are pool/F1-greedy variants whose helper
  phase rarely fires; see baseline findings §2).
- DP total 43,377 vs poolc_notebook 35,723 (+21%) yet DP strictly wins
  8 and ties/wins 26 — diversity exists but is weak.
- **Register rematerialization (measured)**: poolc emitted vs DAG nodes:
  practice_0002 280/245 (+14%), practice_0055 432/312 (+38%),
  practice_0018 429/311 (+38%), scored_0001 318/265 (+20%),
  scored_0002 330/273 (+21%). DP emit: practice_0018 775 emitted vs 357
  nodes (+117%). Belady eviction ignores *rematerialization subtree
  cost*, so cheap-to-recompute and expensive values are evicted alike.

## C. Optimization bottleneck — secondary
- Rewrite: −82 total (−0.23%), improves only 39/200 puzzles.
- LNS (6 s): −302 (−0.86%), improves 101/200.
- On the 8 worst practice puzzles, rewrite+LNS gain exactly **0**:
  local rewrites cannot repair a globally poor constructor DAG.
- Caveat: these gains are measured from *constructor* DAGs. Gains from
  *portfolio* DAGs (the scored ≤110,000 vehicle) are unknown — that is
  exactly what the Phase 4 experiment measures before choosing changes.

## D. Runtime bottleneck
Stage time shares (full practice run, 3,086 s summed stage-seconds):
LNS 28.9% (891 s), three poolc runs 46.2% (1,426 s), DP 14.2% (439 s),
rewrite 10.7% (332 s). Best-of-constructors buys −1.77% for 60% of
runtime; LNS buys −0.86% for 29%. Any further scored optimization must
allocate time by expected gain (puzzle overhead), not uniformly.

## Top-3 bottlenecks by measurable impact
1. **Construction quality on independent/mixed families** (69% of practice
   overhead; zero downstream recoverability). For the scored goal this
   appears as: portfolio programs sit 97,562 instructions above the
   trivial lower bound (124,460 vs need 26,898) and poolc-from-scratch
   is 1.33× worse than portfolio on identical IDs (Phase 2, n=50) — so
   constructors cannot substitute for portfolio; improving portfolio
   programs themselves is the only credible route to ≤110,000.
2. **Register rematerialization** (+14…38% poolc, up to +117% DP on hard
   puzzles) — inflates every from-scratch candidate; cost-blind Belady.
3. **Optimizer yield vs time on hard DAGs** (rewrite/LNS ≈ 0 gain where
   overhead is largest; uniform time allocation wastes budget).

Phase 4 therefore targets bottleneck #1 via its scored manifestation:
measure rewrite/LNS gain curves *on portfolio DAGs* (subset experiment),
then allocate a prioritized, checkpointed improvement loop by overhead.

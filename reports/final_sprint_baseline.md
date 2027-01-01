# Final Sprint — Phase 0 Baseline (inspection, no algorithm changes)

Date: sprint start. Branch `arena/059919d6-santa` (PR #1 open), HEAD `e4da358`.
Working tree clean at inspection; existing PR remains the delivery vehicle.

## Repository state (verified by command output)
- Tests: `python -m unittest discover -s tests` → **32 tests OK**.
- Datasets: practice 200 puzzles (unique IDs, need sum 5,288, avg need 26.4);
  scored 1000 puzzles (unique IDs, need sum 26,898, avg need 26.9).
- Scored submission on disk: **124,460 instructions, invalid=0, rows=1000**
  (md5 `be6f339090cf294b9e952566774d2f41`). Backup taken:
  `submissions/submission_backup_124460.csv` (identical md5). **P0 safeguard in place.**
- Practice submission on disk: 34,708, invalid=0, rows=200 (recorded benchmark).
- Architecture (unchanged this phase): `puzzle_loader`, `validator`,
  `portfolio_manager` (ID-exact, optional), `pool_constructor` (C++ poolc),
  `dp_constructor` (+ `factor_search`, `residual_search`, `dag`,
  `register_manager`), `rewrite_optimizer` (relink/relink2/target-guided,
  subprocess), `lns_optimizer` (C++ LNS, subprocess), `candidate_ranker`
  (validate-all, shortest-valid), `solver` (pipeline + checkpointed dataset runs),
  `submission_writer`. Scripts: `run_practice`, `run_scored`, `solve_one`, `benchmark`.

## Known limitations carried into the sprint (from baseline findings)
1. Complete 1000-puzzle scored set has **not** been solved from scratch
   (subset evidence only: first-10 full pipeline = 1,938 vs portfolio 1,400).
2. poolc lengths are mildly machine-dependent (`maxms` wall-clock budget).
3. `relink2` can raise on some DAGs (guarded upstream); LNS sometimes emits
   no candidate (`emit-fail`) — both preserve the incumbent.
4. DP constructor ≈ poolc on practice (26/200 strict wins) — diversity candidate.

## Sprint goal and arithmetic
Target: scored total ≤ **110,000** (from 124,460 ⇒ −14,460, −11.6%).
Lower-bound sum (need) = 26,898 ⇒ overhead must fall 97,562 → ≤83,102 (−14.8% of overhead).
No result will be claimed without command output; portfolio and
from-scratch numbers will only ever be compared on identical puzzle IDs.

# Adaptive Portfolio Superoptimization — Final Report

Target: ≤110,000 total instructions (from 124,460; required −14,460).
**Result: 124,460 verified (invalid=0) — target not met.** Every claim
below is labeled measured vs estimate. No subset result is extrapolated
to the full set; the two full-set measurements (intelligence analysis,
Stage D sweep) cover all 1,000 puzzles directly.

## 1. Original architecture
Modular solver (`src/santa_solver/`): `solver.py` orchestrates, per
puzzle, portfolio (optional, ID-exact) + 3× poolc configs + DP →
validator ranking → rewrite subprocess (relink/relink2/target-guided)
→ LNS subprocess (C++), validate-before-accept at every step,
checkpoint/resume, parallel. Scoring = emitted program length
(rematerialization counts). See `system_analysis.md` Q1–Q7 in full.

## 2. Architecture improvements (this sprint)
- `src/santa_solver/adaptive.py` — CandidatePool (best-known-valid
  forever, exact-hash dedup, dominance pruning, provenance records),
  measured arm-statistics fitting, adaptive arm policy (cheap-first,
  retirement after ≥20 zero-gain trials per stratum, near-floor cap),
  checkpointed budgeted runner reusing existing wrappers (no duplicate
  optimizer functionality).
- `scripts/adaptive_analysis.py` — per-puzzle intelligence for all
  1,000 puzzles (`puzzle_intelligence.{json,csv}`).
- `scripts/adaptive_stage.py` — staged (A/B/C) identical-ID arm
  experiments; `scripts/adaptive_sweep.py` — Stage D CandidatePool sweep.
- Tests: 39/39 OK (7 new adaptive tests).

## 3. New optimization methods
None kept. Guided-stochastic prototype class (LNS equal-move variants:
eq=0.8 seed 3, 10 s; deep=2, 20 s seed 42) measured 0 wins on its staged
trials, so per mission §3C no new stochastic optimizer was built.
Depth-4 DP prototype on the small-need stratum: valid but +27–35% vs
incumbent on 5/5 puzzles — rejected.

## 4. Rejected approaches and reasons (all measured)
- Rewrite/LNS/target-guided on portfolio: 0 wins / 100 trials/arm
  (Stages A–C) and 0/1,000 puzzles (Stage D, cheap arms).
- Viktor snapshot merge (prior sprint): 0 strictly better taps.
- poolc seed/config/long sweeps: plateau 1.25–1.5× above incumbent.
- DP constructor (depth 3 and 4): 1.3–2.4× worse on hard families.
- Remat-aware allocator variants: −1.2% mixed on DP DAGs; remat-emit
  LNS patch regressed portfolio emission (260→301) — rejected.
- Dead/dup elimination: safe rules, but portfolio-wide waste is
  exactly 1 repeated production and 0 dead values in 124,460.

## 5. Per-puzzle results
Per-puzzle intelligence and per-arm outcomes are in
`puzzle_intelligence.json`, `stage{A,B,C}_results.jsonl`, and
`stageD_ledger.jsonl` (1,000 rows). No puzzle improved; no selection
change was made anywhere (best-known = portfolio everywhere).

## 6. Overall score progression
124,460 (baseline, preserved) → 124,460 (final, verified).
Gap to target remains 14,460 (11.62%). Demonstrated reducibility by
all measured arms = 0; the remaining overhead (97,562 over need-sum)
is construction cost that current constructors cannot undercut
(from-scratch best is 1.33× the bank on identical IDs, n=50).

## 7. Runtime measurements (measured)
Stage A ~4 min; Stage B ~7 min; Stage C ~5 min (new puzzles);
Stage D 1,216 s for 1,000 puzzles (rewrite 187 s + tg5 72 s + LNS
2,172 s stage-seconds over 2 workers). Arm stats: `arm_stats_v2.json`
(all gain/sec = 0.0000 measured).

## 8. Validation results
`submissions/submission.csv`: md5 `be6f339090cf294b9e952566774d2f41`
(identical to backup), official validator: **124460, invalid 0,
rows 1000**. 39/39 unit tests OK. Every candidate in every experiment
was independently validated; accepts required strictly-shorter+valid.

## 9. Final submission location
`submissions/submission.csv` (backup: `submissions/submission_backup_124460.csv`).

## 10. Remaining opportunities (estimates, clearly labeled)
Estimated-only directions, none claimed as results: (a) pressure-aware
construction for 1–4-start puzzles, where overhead concentrates and
poolc DAGs peak at 70–78 live values (measured) — a constructor that
builds pressure-feasible, sharing-rich DAGs could plausibly close part
of the 1.33× from-scratch gap; (b) rematerialization-costed LNS
accounting (accept moves by *emitted* length, not DAG count) — prior
naive patch regressed, proper cost integration untested; (c) exact
synthesis for the small-need stratum (need≤10, len≥30: ~20 puzzles) —
depth-4 DP prototype suggests the bank is strong there too.
Reaching −11.62% requires at least one of these to work at scale;
nothing measured this sprint or last supports claiming it is close.

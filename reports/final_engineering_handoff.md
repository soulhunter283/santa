# Phase 7 — Final Engineering Handoff

## Status
- Branch `arena/059919d6-santa`, PR #1 (open). Sprint artifacts added on
  top of commit `e4da358`; **no algorithm code changed this sprint**
  (Phase 4 rule: keep only measured improvements; none qualified).
- Validated incumbent: `submissions/submission.csv` = **124,460,
  invalid=0** (official validator re-run at sprint end). Backup:
  `submissions/submission_backup_124460.csv` (md5-verified identical).
- Sprint target ≤110,000: **not met** — every measured avenue on
  identical IDs was saturated (0 gains) or regressing; details in
  `reports/targeted_improvement.md` (§E1–E7). This is a measured
  negative result, not an unverified claim.

## What was delivered this sprint
- Phase 0: `reports/final_sprint_baseline.md` (baselines, target math).
- Phase 1: practice-30 exact reproduction (5,074 = 5,074).
- Phase 2: scored-50 from-scratch evaluation, portfolio explicitly
  unused (`scripts/eval_from_scratch.py`): 50/50 valid, 8,531 vs
  portfolio 6,416 on identical IDs (1.33×).
  (`reports/from_scratch_scored_evaluation.md`)
- Phase 3: `reports/bottleneck_analysis.md` (construction quality,
  rematerialization, optimizer yield — all from recorded measurements).
- Phase 4: `reports/targeted_improvement.md` + experiment JSON/logs.
- Phase 5: `reports/final_benchmark.md`. Phase 6:
  `reports/final_submission_verification.md`.

## Verified state
- Tests: 32/32 OK (`python -m unittest discover -s tests`).
- Practice full benchmark (preserved): 200/200 valid, 34,708.
- Scored submission: 124,460 invalid=0 rows=1000.

## Known limitations / honest gaps
- From-scratch scored quality is 1.33× portfolio — constructors cannot
  yet substitute for the bank; LNS emit-fails on poolc DAGs with peak
  pressure 70–78 > 48 (remat-emit patch measured and REJECTED:
  portfolio 260→301). A pressure-aware constructor or
  rematerialization-costed LNS accounting is the research direction
  for any future ≤110,000 attempt; it is a new-algorithm effort, not
  a parameter tweak.
- poolc `maxms` budgets are wall-clock based: exact reproduction is
  machine-dependent in principle (Phase 1 reproduced exactly on this
  machine).

## Reproduce
```
python3 -m unittest discover -s tests
python3 src/santa_solver/validator.py submissions/submission.csv data/input/puzzles.csv
python3 scripts/eval_from_scratch.py --puzzles data/input/puzzles.csv --limit 50 --workers 2
python3 scripts/run_practice.py   # full 200-puzzle practice benchmark (slow)
```

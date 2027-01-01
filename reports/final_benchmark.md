# Phase 5 — Final Benchmark (identical subsets, identical metrics)

All comparisons below use identical puzzle IDs and the same metric
(total instructions; validity by independent `validate_program`).

## Practice (200 puzzles, from scratch) — reproduced
- Full benchmark (previous session, preserved): **34,708** total,
  200/200 valid (poolc-only 35,723 → +constructor diversity 35,092 →
  +rewrite 35,010 → +LNS 34,708), 1,550 s. `reports/practice_benchmark.{json,md}`.
- Phase 1 rerun, first 30 (this sprint): **5,074 = recorded 5,074**,
  zero per-puzzle differences. `reports/phase1_practice30_{checkpoint.jsonl,summary.json,subset.csv}`.

## Scored from scratch (portfolio=None) vs portfolio — identical IDs
| subset | from-scratch (valid) | portfolio | ratio |
|---|---:|---:|---:|
| first 10 | 1,938 (10/10) | 1,400 | 1.384× |
| first 50 | 8,531 (50/50) | 6,416 | 1.330× |
`reports/from_scratch_scored_50_{checkpoint.jsonl,summary.json,csv}`.

## Portfolio improvement arms (identical IDs) — null results measured
| experiment | n | gain |
|---|---:|---:|
| rewrite/LNS/target-guided cumulative (E1) | 24 worst-overhead | 0 |
| stronger probe incl. LNS 20 s deep=2 (E2) | 9 | 0 |
| Viktor snapshot merge (E3) | 11 proposals | 0 |
| poolc 6-seed best-of vs portfolio (E4) | 4 hard | still 1.35–1.51× worse |
| remat-aware allocator on DP DAGs (E5) | 8 | −1.2% mixed, rejected |
No candidate beat the incumbent on any identical-ID comparison.

## Conclusion
Final validated scored submission remains **124,460** (invalid=0).
The ≤110,000 target was not met; see `reports/targeted_improvement.md`
for the measured reasons. No algorithm was changed in this sprint
(per the keep-only-if-measured-better rule), so baseline == final
algorithm; only measurement harnesses and evidence were added.

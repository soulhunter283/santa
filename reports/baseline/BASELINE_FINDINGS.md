# Phase 1 — Inspection findings (confirmed evidence vs hypotheses)

## 1. Verbatim notebook run on practice_puzzles.csv — reproduced failure

Setup: sequential execution of `santa_and_its_elf.ipynb` code cells
(markdown skipped, `%%writefile` emulated), with
`SANTA_INPUT_ROOT=<dir containing practice_puzzles.csv copied to puzzles.csv>`,
`SANTA_OUTPUT_ROOT=<work dir>`, `TEST=1`, Agg backend.

Cells 2 (toy merge), 5 (input discovery), 6–13 (`%%writefile` helpers),
15 (target-guided smoke test: 3 → 2 instructions), 17 (g++ compile of
`lns`/`poolc`), 18 (embedded load: **124460**) all pass. Cell 19 fails:

```
ValueError: Embedded portfolio IDs do not match puzzles
```

Root causes (all confirmed in source):

1. **Input discovery (cell 5)** looks for a file literally named
   `puzzles.csv` and explicitly excludes names containing `practice`;
   defaults are the Kaggle paths `/kaggle/input`, `/kaggle/working`
   (env-overridable, but the filename filter is not).
2. **Hard portfolio requirement (cell 19)**:
   `if set(raw) != set(P): raise ValueError(...)`. The embedded bank
   (cell 18) contains exactly `scored_0001..scored_1000` (verified:
   1000 programs, 124,460 instructions, ID set == puzzles.csv).
   Practice IDs `practice_0001..0200` can never match.
3. **Cell 21** would also fail next (`proposals <= set(P)` check, and
   `initial_score > 124460` guard) — the whole notebook is scored-only.
4. **Search (cell 22)** assumes `programs[pid]` (embedded) already
   exists as the incumbent best; poolc/DP-style construction is only
   ever an *improvement candidate*, never the primary constructor.

## 2. Why poolc from scratch is weak — confirmed

`poolc` (cell 9) phases on hard puzzles (`POOLC_STATS=1`,
practice_0002, need=29): prog=280, nodes=245, helper2=0, helper1=0,
two=0, **build=242**. Confirmed weaknesses:

- **bestHelper almost never fires.** It adds an F1 value `u` that is one
  op from uncovered targets via residuals `T-k, T+k, k-T, T/k, T*k, k/T`
  for pool `k`. For large targets those residuals essentially never land
  in F1 (which is tiny early: 14 values over starts [7,18,19]), so the
  helper phase is dead and targets fall through to per-target
  split-encoding (`build`), with little cross-target sharing.
- **Split encoder uses a fake cost.** `est(v)` = 0 (in pool) / 1 (in F1) /
  `EA + log2(v)/EB` otherwise. Candidate bases `B` (pool ∪ F1) and
  splits `x = q*B ± r` are ranked by this estimate, not by exact
  incremental DAG cost, and there is no memoised exact cost for `q`/`r`.
- **Register rematerialization tax.** Emit re-executes evicted sub-DAGs:
  280 emitted vs 245 nodes on practice_0002 (+14%).
- **Time-capped restarts.** `runs` are cut off by `maxms`, so results are
  machine/load dependent (noted as a reproducibility caveat; seeds are
  deterministic, wall-clock budgets are not).

Parameter sweep (11 practice puzzles, identical metric; details in
`poolc_sweep_log.txt` / `poolc_sweep_results.json`): notebook TEST total
2370; W2 2368; HUB 2368; W2+HUB 2364; defaults+ 2394; EB3 2391; EB8 2521;
JIT0 2361. **Parameters are not the bottleneck** (<0.4% spread among the
reasonable ones). Enabling the notebook-disabled lookahead (W2) and
collision hubs (HUB) changes almost nothing because the helper phase
rarely fires at all. Best-of-8-configs oracle per puzzle: 2305 (−2.7%).

## 3. Normalized comparisons (same puzzles, same metric)

| comparison | poolc from scratch | portfolio | ratio |
|---|---:|---:|---:|
| 10 scored puzzles (every 100th) | 1128 | 833 | 1.354 |

Per-puzzle examples: scored_0001 poolc=318 vs portfolio=214 (1.49x);
scored_0301 poolc=4 vs portfolio=4 (1.0x). The often-quoted
"318 vs 124k" mixes one puzzle with a 1000-puzzle total and is invalid.

Other reference scores (independent validator, `validator.score_submission`):
- Embedded portfolio on all scored: **124,460** (invalid=0).
- Kaggle `sample_submission.csv`: valid but naive, **1,490,379**.

## 4. Original pipeline from scratch on practice (200/200 valid)

Original notebook search (poolc TEST params seed 1 → rewrite_one with
1.5 s timeout → LNS `--time 2`), run by `practice_test/run_practice.py`
(evidence: `practice_round1_original_pipeline_*.json*`):

| stage | total instructions |
|---|---:|
| poolc only | 36,287 |
| + rewrite | 36,204 |
| + rewrite + LNS | **35,839** |

Average 179.2/puzzle; lower-bound sum 5,288 (ratio 6.78x). Rewrite+LNS
gain only 1.2% over poolc because they are *local* rewrites of an
already bloated DAG. Notable: `relink2.improve2` can raise `TypeError`
(on practice_0002) — the notebook's `rewrite_one.py` catches it;
LNS emits no candidate at all on some DAGs (`emit-fail` on stderr).

## 5. DP constructor experiments (what was tried, what the data said)

A Python exact-cost DP constructor was prototyped (pool + F1 frontier,
plans: two-op, two-helper, splits with exact recursive costs, factor
pairs via Pollard-Rho, halving fallback):

- v1 (cheapest-target-first, depth-3, no prefilter): practice_0006
  (medium) **23 vs poolc 31**, but unbounded time/memory on hard
  puzzles (all-live depth-3 search; halving step lists concatenated
  without dedup grow exponentially — fixed by dedup-by-result).
- v3 (prefiltered splits, smallest-first): subset of 8 practice puzzles
  1185 vs poolc 1062 (**+12% worse**), ~0.5–5 s/puzzle.
- v4 (cheapest-first with v3 planner): 1084 (+2%), up to 9.5 s/puzzle.

Bugs found by validation during prototyping (all fixed + regression
tests): missing F1-base build step in split plans; reversed `-`
orientation in two-helper steps; Belady fallthrough not clearing the
evicted holder (stale register alias → swapped operands).

Conclusion: the DP constructor is **kept as an additional candidate**
(it wins occasionally, e.g. scored_0001: 303 vs poolc 318) but does not
replace poolc as the primary constructor on practice data. The final
pipeline's measurable constructor improvement comes from running
several poolc configs/seeds (+ DP) and keeping the shortest validated
program per puzzle.

## 6. Hypotheses (not confirmed)

- Practice/scored puzzles appear synthetically planted (families:
  tiny/independent/shared/multiplicative/mixed), but the exact
  generator was not available; no claim is made about planted program
  lengths. `lower_bound` in practice_puzzles.csv is exactly the
  trivial bound (distinct non-start targets), verified for all 200 rows.

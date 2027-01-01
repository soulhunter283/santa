# Phase Zero — System Analysis (existing solver, measured)

## 1. Exact competition metric
Total = sum over the 1,000 scored puzzles of the number of instructions
in the submitted program for that puzzle. Lower is better. Validity is
per-puzzle (official rules in `src/santa_solver/validator.py`,
`check_program`/`validate_program`): 48 registers (puzzle `registers`),
starts in registers 0..k−1; instruction `[op,i,j,d]`, op ∈ {+,-,*,/};
reads before write; subtraction result positive; division exact; every
produced value a positive integer ≤ `value_limit`; sources defined before
use; every target must appear in some register at some point; ≤4096
instructions/puzzle; JSON cell ≤131,072 bytes. Submission CSV: exactly
`id,program`, ids `scored_0001..scored_1000` once each.

## 2–3. When is cost counted; does rematerialization count?
Cost is counted **after register emission**, on the final emitted program
(`len(program)`; validator only gates validity, `candidate_ranker` ranks
by emitted length). **Rematerialization counts fully**: an evicted value
recomputed during emission adds real instructions to the emitted program
and hence to the score. Measured: poolc emits +14…38% over its DAG node
count on hard puzzles (e.g. practice_0055: 432 emitted / 312 nodes);
DP emit on practice_0018: 775 emitted / 357 nodes (+117%). Optimizing
DAG node count alone is therefore a proxy, not the metric — all
acceptance decisions in this repo use validated emitted length.

## 4. Additional constraints
Per-puzzle ≤4096 instructions and ≤128 KiB JSON cell (both checked by
`validate_program`); portfolio currently max len 265, so neither binds.
Registers column is read per puzzle (all scored = 48).

## 5. Existing optimization methods (inventory — no duplicates built)
- **poolc** (`native/poolc.cpp`, wrapper `pool_constructor.py`): planted-pool
  greedy constructor — best-helper growth, two-helper lookahead (W2),
  collision hubs (HUB), split-encoder fallback (`build`), Belady emit with
  rematerialization. 3 production configs/seeds in `SolverConfig`.
- **DP constructor** (`dp_constructor.py`): exact-cost plan search (depth 3)
  over a DagBuilder pool; `halve()` split encoder; diversity candidate
  (strictly wins 8/200 practice, much worse overall).
- **Factor/residual search** (`factor_search.py` Pollard rho/divisors,
  `residual_search.py` F1 steps/helper hits) — primitives used by DP.
- **Rewrite** (`native_py/relink.py`, `relink2.py`, `target_guided.py`):
  local DAG rewrites + target-guided rebuild; run in subprocess with
  timeout (`rewrite_optimizer.py`); branches accepted only if validated
  strictly shorter (`candidate_ranker.accept_if_shorter`).
- **LNS** (`native/lns.cpp`): large-neighbourhood search over the value
  DAG (remove dominator/private regions, re-derive via pool/F1 search,
  depth≤3 + optional depth-4 stream, equal-move acceptance, helper move);
  linear-scan emit (no rematerialization). Subprocess wrapper
  `lns_optimizer.py`.
- **DAG/register** (`dag.py`, `register_manager.py`): first-producer DAG,
  DFS schedule, Belady allocator with rematerialization.
- **Portfolio** (`portfolio_manager.py`): 1,000 extraction-verified scored
  programs (124,460), matched by exact ID only; optional everywhere.
- **Orchestration** (`solver.py`): shared pipeline for practice/scored/
  single; parallel threads over subprocesses; JSONL checkpoint/resume;
  best-valid-only at every stage; per-stage lengths/times recorded.

## 6. Safe combinations
poolc/DP/portfolio candidates → rank (validator) → rewrite branches →
LNS → validate-before-accept at each step. All stages are
failure-isolated (subprocess + timeout); an invalid/None candidate never
displaces the incumbent. LNS requires pressure-feasible input DAGs
(its emitter forbids rematerialization): portfolio programs qualify;
poolc DP-emitted DAGs often peak at 70–78 live values > 48 and LNS
emit-fails on them (measured, `reports/targeted_improvement.md` E7).

## 7. Where overhead lives (measured, full scored set)
From `scripts/adaptive_analysis.py` over all 1,000 portfolio programs
(`puzzle_intelligence.json`): total 124,460 vs need-sum 26,898 →
overhead 97,562. Median len 113, overhead 83, ratio 3.84×, max len 265.
Trivial waste is ~absent portfolio-wide: repeated productions sum to
**1 instruction**, dead values **0**. Targets are 47 bits median with
3.5 starts median; median fraction of targets one op from starts = 0 —
the cost is overwhelmingly *construction* (building large shared
intermediates), not emission waste in the incumbent. Prior sprint E1–E7
measured rewrite/LNS/snapshot/seed-sweeps at 0 gains on bank programs;
this sprint re-tests portfolio-wide in stages (below) rather than
assuming.

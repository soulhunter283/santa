# Phase 1 + Phase 2 — Reproduction and Independent Scored Evaluation

## Phase 1: practice reproducibility (measured)
- Unit tests: 32/32 OK (`python -m unittest discover -s tests`).
- Reran the full default pipeline on the first 30 practice puzzles
  (`scripts/eval_from_scratch.py`, portfolio=None — practice has no
  portfolio): **30/30 valid, total 5,074 instructions, 214.5 s**.
- Comparison on identical IDs vs the recorded full-benchmark checkpoint:
  **5,074 vs 5,074 — exactly reproduced, zero per-puzzle differences.**
  (poolc `maxms` budgets are wall-clock based, so exact reproduction is
  machine-dependent in principle; on this machine it reproduced bit-for-bit
  in program lengths. Recorded full-200 benchmark remains 34,708 —
  see `reports/practice_benchmark.md`; not re-run wholesale this sprint
  to preserve budget for the scored goal, subset reproduction above is
  the measured check.)

## Phase 2: scored from-scratch evaluation (P1 gate)
Method: `scripts/eval_from_scratch.py --puzzles data/input/puzzles.csv
--limit 50` — the shared `SolverConfig` pipeline (3× poolc configs/seeds
+ DP → ranking → rewrite → LNS) with **`portfolio=None` explicitly**;
parallel (2 workers), checkpointed per puzzle to
`reports/from_scratch_scored_50_checkpoint.jsonl`. (Equivalent earlier
sequential check via `run_scored.py --no-portfolio --limit 10`: 1,938.)

Results (first 50 scored puzzles, file order):
- **50/50 valid, 0 failed, 0 invalid** on independent re-validation.
  No portfolio entry was used (none loaded); every program was
  constructed from the puzzle alone.
- Total **8,531 instructions** (avg 170.62/puzzle), runtime 381.7 s.
- Stage totals on identical IDs: poolc_notebook 8,826 → best-of
  constructors (`initial`) 8,661 → +rewrite 8,634 → +LNS **8,531**.
- Same-50 portfolio total (identical IDs, for comparison only):
  **6,416** ⇒ from-scratch/portfolio ratio **1.33×**; from-scratch wins
  or ties the portfolio on **0/50** puzzles.
- Failure classification: none (no construction, emission, or validation
  failures occurred).

**Decision gate: passed.** The solver reliably constructs valid
solutions independently on scored puzzles. The gap to the portfolio
(1.33× on identical IDs) is a *quality* gap, not a correctness gap —
and it confirms the portfolio total (124,460 over all 1,000) must not
be cited as from-scratch generalization. Reaching ≤110,000 therefore
requires improving the portfolio programs themselves (Phase 4) while
keeping from-scratch construction as the verified fallback.

# Phase 4 — Targeted Improvement Investigation (measured; candidate rejected)

## Question
Phase 3 (bottleneck_analysis.md) identified: (1) construction quality on
independent/mixed families, (2) register rematerialization, (3) optimizer
yield on hard DAGs. Phase 4 required ONE targeted improvement, kept only
if measured better without correctness loss. Because the ≤110,000 goal
targets the **scored portfolio total** (124,460), every candidate avenue
was measured on portfolio programs first. All results below are on
identical puzzle IDs with independent `validate_program` checks.

## Experiments (all measured, none assumed)

### E1. Portfolio gain curves — SATURATED (n=24 highest-overhead puzzles)
Cumulative arms per puzzle: notebook rewrite defaults; target-guided
5 s; LNS 2 s / 6 s; rewrite again. **0/24 accepted at any arm**
(portfolio 6,109 → 6,109). See `reports/phase4_experiment_results.json`,
`logs/phase4_experiment.log`.

### E2. Stronger-than-notebook probe (n=9: worst-4 + mid-4 + scored_0001)
target-guided 15 s (maxiter 16, pool 96); relink/relink2 with cap 2²⁶;
LNS 20 s deep=2 seed42; LNS 20 s deep=1 seed123. **0/9 gains**
(`logs/phase4_probe.log`).

### E3. Viktor snapshot merge (notebook cell 21)
Digest-verified; 11 proposals; **0 strictly shorter** than the embedded
bank. The extracted portfolio already includes the snapshot effect.

### E4. poolc from-scratch ceiling vs portfolio (seeds 1–6, notebook cfg)
scored_0051: best 392 vs portfolio 260; scored_0183: 387 vs 265;
scored_0069: 365 vs 262; scored_0001: 300 vs 214. Seed luck is nearly
exhausted (<3% spread); maxms-budget scaling previously measured <0.4%.

### E5. Register-rematerialization allocator variants (DP DAGs, n=8)
Score-based eviction: 2,722 vs Belady 2,755 (−1.2%, mixed per-puzzle);
pure remat-cost: 4,287 (much worse). Not a credible −11.6% lever;
rejected (would also need a C++ port for poolc parity).

### E6. DP constructor on 1–2-start 60-bit-target puzzles (the worst family)
scored_0051: DP 347 nodes → 577 emitted vs portfolio 260. DP's plan
search costs ≥2× the bank on this family. Rejected.

### E7. LNS emit-fail root cause + rematerializing-emit patch (CANDIDATE — REJECTED)
Discovery (measured): poolc output DAGs peak at **70–78 live values**
(limit 48; list-scheduling only reaches 61–68). LNS's linear-scan emitter
(forbids rematerialization) therefore emit-fails on poolc candidates
(`scored_0051 394 -> emit-fail`); portfolio programs are
pressure-feasible by construction. Patch experiment (`/tmp/lns_remat.cpp`,
not integrated): Belady+rematerialization emit inside LNS.
Results: poolc_0051 394→393 (−1, valid); poolc_0183 →497 emitted
(rematerialization blowup, worse); **portfolio_0051 260→301 and
portfolio_0183 265→332 emitted** — pressure-feasibility was
load-bearing for the old emitter's quality. **Rejected: measured
regression risk, no reliable gain.** Evidence: this report +
`logs/phase4_probe.log`; patch intentionally NOT merged.

## Decision
Per sprint rule ("keep only if measured better without correctness loss;
revert otherwise"), **no code change is kept**. The portfolio programs
are the saturated output of the same optimizer family; the from-scratch
constructors are 1.33–2.2× worse on the hardest families and cannot
substitute. **The ≤110,000 target (−14,460 instructions, −11.6%) is not
reachable with the current toolchain in this session** — every measured
avenue on identical IDs yields 0 to −0.2%. Reaching it would require a
new construction/optimization algorithm class (e.g., pressure-aware
DAG construction for 1–2-start puzzles, or a stronger large-neighbourhood
search with rematerialization-aware costing), which is out of scope for
a single targeted change and was not faked.

## What WAS kept (evidence, not algorithm changes)
- `scripts/eval_from_scratch.py` (Phase 2 harness, portfolio=None,
  checkpointed) — enables the honest from-scratch measurement above.
- This report + `reports/phase4_experiment_results.json` +
  `logs/phase4_experiment.log`, `logs/phase4_probe.log`,
  `logs/phase4_remat.log` as reproducible evidence.
- Incumbent `submissions/submission.csv` (124,460) untouched (P0);
  backup at `submissions/submission_backup_124460.csv` verified identical.

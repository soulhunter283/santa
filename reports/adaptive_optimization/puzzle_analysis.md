# Phase One — Per-Puzzle Intelligence (all 1,000 scored puzzles)

Artifact: `reports/adaptive_optimization/puzzle_intelligence.{json,csv}`
Generator: `scripts/adaptive_analysis.py` (validates every portfolio
program independently while analyzing).

## Measured population facts
- Total 124,460 (invalid 0), need-sum 26,898, overhead 97,562.
- len: min 2, median 113, max 265. need (#targets): 1..32, median 30.
- overhead: median 83, max 233 (scored_0183: 265−32). ratio median 3.84×.
- n_start: 1..8 (39 puzzles have a single start; median 3).
- max target size: median 47 bits, up to 60 bits; starts are small.
- Fraction of targets one operation from starts (F1 coverage): median 0.
- Repeated productions (same value produced >1×) portfolio-wide: **1**.
  Dead values (produced, non-target, never used): **0**.
- Peak live values under program order (proxy): median 39; 242 puzzles
  proxy >48 — dominated by transient operand+result counting, so this
  is a scheduling-pressure *indicator*, not a register-feasibility claim
  (all programs validate under 48 registers by construction).

## Interpretation (measured, not assumed)
1. There is no pool of trivially deletable instructions (dup=1, dead=0
   over 124,460). Any real reduction must find *structurally different*
   derivations, i.e. search, not cleanup.
2. Overhead concentrates where targets must be *built* from few/small
   starts (top-overhead puzzles have 1–4 starts, 32 targets, ~58-bit
   targets). The bank spends ~230 instructions building shared
   intermediates; poolc-from-scratch spends ~390 on the same puzzles
   (prior sprint E4) — construction quality, not emission, is the gap.
3. High len alone ≠ high opportunity: e.g. scored_0450 tops the v1
   proxy only via the single duplicate production in the whole set.
   Opportunity must be re-scored with *demonstrated* reducibility from
   staged experiments (v2), per mission §1.

## Opportunity score v1 (proxy prior, for stratification only)
`0.4·overhead + 10·(dup_extra+dead) + 20·f1_cover_frac` — overhead is the
only large term; dup/dead ≈ 0 everywhere (measured), f1_cover ≈ 0
median. v1 is used only to stratify Stage A/B samples. The operational
score (v2) replaces proxies with measured per-arm gains/runtimes from
the staged experiments and the portfolio-wide rewrite sweep:
`expected_reduction_per_second(p) = Σ_arms P(arm gains on p)·E[gain|arm] / E[runtime|arm]`,
with P estimated from arm success on comparable puzzles (opportunity
strata), never from len alone.

## Strata for staged evaluation (identical-ID discipline)
- S1 top-overhead (top 2% by overhead)
- S2 mid-overhead representative (seeded random within len deciles)
- S3 high-ratio small-need outliers (need≤10, len≥30) — plausible exact-
  search targets if construction is wasteful there
- S4 tiny (len≤6) — sanity floor; expected gain ≈ 0, cheap to confirm
Stage A = 10 puzzles across S1–S4; Stage B = 50; Stage C = 100; Stage D =
portfolio-wide cheap arms with checkpointing. Results recorded per arm
per puzzle; subset results are never extrapolated to full-set claims.

## v2 re-score (measured, after Stages A–D)
Stage A (n=10) + B (n=50) + C (n=100 union) ran 9 arms each (rewrite,
tg5, LNS6, LNS10-eq08, 3× poolc, DP, rewrite→LNS chain; Stage A also
LNS20-deep2 and poolc-long): **0 wins in 100 trials per arm**, gain/sec
= 0.0000 for every arm×stratum (`arm_stats_v2.json`). Stage D then ran
the three cheap arms over all 1,000 puzzles: rewrite and tg5 returned
equal-length valid programs on 1,000/1,000; LNS emitted a shorter
program on 0/1,000. The v2 expected-reduction-per-second is therefore
0 for every measured arm — the adaptive policy correctly retires these
arms and stops spending compute, which is the system working as
designed, not a modeling failure. Opportunity now exists only for
*unmeasured* algorithm classes (see final_report.md §10); proxies must
not be used to claim otherwise.

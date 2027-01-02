# Phase Four — Search-Space Pruning Analysis

Rule applied throughout: only *proven-safe* pruning (w.r.t. the emitted
instruction metric + validator semantics) may discard candidates/states;
heuristic rules may only re-order exploration, never guarantee optimality.

## Proven-safe (implemented in `src/santa_solver/adaptive.py`)
1. **Duplicate-state elimination** — exact program hash (SHA-256 of
   canonical JSON) per puzzle; a bit-identical program can never beat the
   incumbent it duplicates. Safe: identical program ⇒ identical cost/validity.
2. **Dominance pruning** — a validated candidate with
   `len >= incumbent_len` cannot improve the total (metric is sum of lens,
   puzzles independent); its program bytes are dropped, record kept.
   Safe: acceptance rule is strictly-shorter-only anyway.
3. **Dead-value elimination (analysis-verified)** — an instruction whose
   destination value is (a) not a target and (b) never read afterwards can
   be removed without affecting any register value read later or target
   coverage... with one caution: removal shifts no semantics since reads
   bind by register at execution time and the dead value is never read.
   Measured portfolio-wide: **0 dead values in 124,460 instructions** —
   rule is safe but has nothing to act on in the incumbent.
4. **Duplicate-production elimination** — second production of an identical
   value with identical operands is redundant only if the first value is
   still register-resident at second use; in general *not* safe to delete
   blindly (register may have been overwritten). Portfolio-wide measured
   repeated productions: **1 in 1,000 puzzles**. Not implemented as a
   deletion rule; counted as a diagnostic only.
5. **Lower-bound pruning (admissible)** — `need` (#targets not already
   starts) is a lower bound on emitted length* (each target must be
   produced by ≥1 instruction unless it is a start; one instruction
   produces exactly one value). Used only to certify near-optimality
   (e.g. len ≤ need+2 ⇒ at most 2 instructions of slack) and to cap
   budgets — never to discard an incumbent. *Caveat: a target equal to a
   start needs 0 instructions; `need` here counts distinct targets minus
   those in starts per the validator's `need` set semantics.

## Heuristic (prioritization only — explicitly NOT optimality guarantees)
6. **Arm retirement by stratum** — after ≥20 measured zero-gain trials of
   an arm in an overhead stratum, the policy stops scheduling it there
   (`decide_arms`). This is an exploration-order heuristic justified by
   measured saturation (Stage A–C: 0 wins/100 trials per arm); a future
   puzzle could in principle still benefit — hence the Stage D
   portfolio-wide verification sweep for cheap arms rather than blind trust.
7. **Overhead-stratified budgeting** — spend first where measured
   gain/sec was non-zero. Currently measured gain/sec = 0.0000 for every
   arm×stratum (arm_stats_v2.json), so the policy's correct output today
   is "stop expensive search" — the adaptive system working as intended.
8. **Structural-equivalence memoization** — value-level DAG canonical
   forms (same derivation DAG ⇒ same emitted cost under deterministic
   emit) would be safe for *constructor-internal* search; not implemented
   because constructors are external binaries (poolc/LNS) whose internal
   states we cannot memoize without forking them. Recorded as future work,
   not claimed.

## Net effect on the incumbent
Safe rules applied to the portfolio: dup=1 instruction (one puzzle,
scored_0450 — deletion safety not established, left untouched), dead=0.
Pruning therefore frees *compute* (measured: retire saturated arms,
skip expensive constructors), not instructions. Any claim beyond that
would be heuristic presented as guarantee — explicitly avoided.

# Santa 2026 — Elf Calculator Solver

A modular, reproducible solver recovered from `santa_and_its_elf.ipynb`.
The notebook's research components (poolc constructor, relink/relink2
rewrites, target-guided optimizer, LNS engine) are preserved and
benchmarked; its hard dependencies are removed:

- **Portfolio is optional and ID-matched.** Precomputed programs are
  only ever used where the puzzle ID matches exactly; everything else
  is constructed from scratch. (The notebook required the embedded
  scored portfolio and crashed on practice IDs — see
  `reports/baseline/BASELINE_FINDINGS.md`.)
- **Three modes share one core solver + validator**: practice (200),
  scored (1000, competition submission), single puzzle.
- **Best-valid-only safety**: every candidate is replay-validated;
  optimizers run in subprocesses with timeouts and can never displace
  the best-known valid program.

## Quick start

Requires Python ≥ 3.9 (stdlib only) and a C++17 compiler (`g++`) for the
vendored `poolc`/`lns` engines (built on demand into `build/native/`).

```bash
python scripts/solve_one.py --id practice_0001        # inspect one puzzle
python scripts/run_practice.py                        # full 200-puzzle benchmark
python scripts/run_scored.py                          # validated portfolio submission
python scripts/run_scored.py --extract-portfolio      # (re)build data/portfolio from notebook
python scripts/benchmark.py --scored-subset 10        # normalized comparisons
python -m unittest discover -s tests                  # 32 tests (or: pytest)
python -m santa_solver.validator submissions/submission.csv --puzzles data/input/puzzles.csv
```

Installable as a package too: `pip install .` (src layout; no runtime deps).

## Modes

| mode | command | input | output |
|---|---|---|---|
| Practice | `scripts/run_practice.py` | `data/input/practice_puzzles.csv` | `submissions/practice_submission.csv`, `reports/practice_benchmark.{json,md}` |
| Scored | `scripts/run_scored.py` | `data/input/puzzles.csv` (+ optional portfolio) | `submissions/submission.csv` (id,program; validated) |
| Single | `scripts/solve_one.py --id <id>` | either CSV | stage table, validation, coverage |

All paths are CLI-configurable; defaults live in `config/default.yaml`,
search budgets in `config/search.yaml` (mirrored in `SolverConfig`).

## Pipeline (per puzzle)

1. **Candidates** (from scratch): `poolc` with three config/seed
   presets (notebook params ×2 seeds + W2/HUB sweep config) and the
   Python DP constructor (`factor_search` + `residual_search` +
   exact-cost plans). Optional portfolio program joins the candidate
   pool only on an exact ID match.
2. **Rank** with the deterministic replay validator; keep the shortest
   valid program (`candidate_ranker`).
3. **Rewrite**: relink → relink2 → target-guided (vendored from the
   notebook, subprocess-isolated, 8 s timeout).
4. **LNS**: C++ large-neighbourhood search (6 s), accept iff valid and
   strictly shorter.

Stage lengths are recorded per puzzle so reports separate constructor,
rewrite, and LNS contributions on identical puzzles.

## Project layout

```
src/santa_solver/   loader, validator, portfolio, pool/DP constructors,
                    factor/residual search, DAG + register manager,
                    rewrite/LNS wrappers, ranker, solver, submission writer
src/santa_solver/native/     poolc.cpp, lns.cpp (vendored, notebook origin)
src/santa_solver/native_py/  relink.py, relink2.py, target_guided.py (vendored)
scripts/            run_practice.py, run_scored.py, solve_one.py, benchmark.py
tests/              unittest suite (loader/validator/factor/registers/
                    constructor/optimizer/portfolio/submission)
data/input/         puzzles.csv, practice_puzzles.csv (Kaggle inputs)
data/portfolio/     scored_portfolio.json.gz (extracted embedded bank)
reports/            baseline/ (Phase-1 evidence) + practice benchmark
submissions/        generated CSVs (scored submission validated: see below)
config/             default.yaml, search.yaml
```

The original files (`santa_and_its_elf.ipynb`, `puzzles.csv`,
`practice_puzzles.csv`, `sample_submission.csv`, `target_guided.py`)
remain at the repository root untouched; `data/input/` holds copies so
the project is self-contained. Large portfolios live in
`data/portfolio/` (gzip JSON), never in source code.

## Input / output schemas

Puzzle CSV: `id, starting_values, targets, value_limit, registers`
(+ `family, design_tier, lower_bound` for practice). Starting values
occupy registers 0..k−1; registers total 48.

Submission CSV: exactly `id,program`, one row per puzzle ID, program a
JSON array of `[op, i, j, d]` (op ∈ `+ - * /`). Limits: ≤4096
instructions, ≤131072 UTF-8 bytes per cell, values `1..value_limit`,
subtraction positive, division exact, every target produced at least
once. The validator (`santa_solver.validator`) enforces all of it.

## Benchmarks (measured; see reports/)

Practice (200 puzzles, from scratch — a development benchmark, not a
Kaggle score; lower-bound sum = 5,288):

| pipeline | total instructions |
|---|---:|
| original poolc only (notebook TEST params) | 36,287 |
| original + rewrite + LNS (TEST budgets) | 35,839 |
| improved pipeline (best-of candidates + rewrite + LNS) | see `reports/practice_benchmark.md` |

Breakdowns by family/tier and stage timings are in the benchmark report.

Scored (1000 puzzles): validated portfolio submission scores
**124,460** (invalid=0). The Kaggle sample submission scores 1,490,379.
Normalized same-puzzle comparisons (identical puzzles, identical metric):
poolc-from-scratch vs portfolio on 10 scored puzzles: 1128 vs 833
(1.35×); full from-scratch pipeline vs portfolio on the first 10 scored
puzzles: 1938 vs 1400 (1.38×). Run
`python scripts/run_scored.py --optimize` to additionally rewrite/LNS
the portfolio programs, or `--no-portfolio` to construct everything
from scratch.

## Reproducibility notes

- Seeds are fixed everywhere (poolc/LNS/DP are deterministic given a
  seed), **except** poolc wall-clock budgets (`maxms`): under machine
  load fewer restarts fit in the budget, so exact lengths can vary
  slightly between machines. All reported numbers come from runs on
  the development sandbox (2 cores) with the commands above.
- Peak RSS in reports is `ru_maxrss` of the driver (self) and of the
  largest child; per-stage times are wall seconds.

## Known limitations

- `relink2` can raise on some DAGs (guarded; program preserved).
- LNS occasionally emits no candidate (`emit-fail`) on some DAGs.
- The DP constructor is roughly on par with poolc on practice data
  (kept as a diversity candidate; see baseline findings §5).
- Scored `--optimize` is available but not run by default (portfolio
  submission is written as-is, fully validated).

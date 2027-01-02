#!/usr/bin/env python3
"""Mode B — Scored: generate a legitimate competition submission.

Portfolio programs are used ONLY where their puzzle ID matches exactly.
Every matched program is validated independently; puzzles without a
portfolio entry fall back to from-scratch construction (poolc + DP +
rewrite + LNS). Extra portfolio IDs are reported and ignored.

By default the validated portfolio submission is written as-is
(--optimize runs rewrite+LNS improvement over it instead).

Examples:
  python scripts/run_scored.py                      # portfolio submission
  python scripts/run_scored.py --extract-portfolio  # rebuild data/portfolio from notebook
  python scripts/run_scored.py --no-portfolio --limit 10   # from-scratch subset test
  python scripts/run_scored.py --optimize           # rewrite+LNS over portfolio
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa_solver import load_puzzles, validate_program  # noqa: E402
from santa_solver.portfolio_manager import (  # noqa: E402
    load_portfolio, save_portfolio, match_portfolio, extract_embedded_from_notebook)
from santa_solver.solver import SolverConfig, solve_puzzle  # noqa: E402
from santa_solver.submission_writer import write_submission  # noqa: E402
from santa_solver.validator import score_submission  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--puzzles", default=str(ROOT / "data/input/puzzles.csv"))
    ap.add_argument("--portfolio", default=str(ROOT / "data/portfolio/scored_portfolio.json.gz"))
    ap.add_argument("--notebook", default=str(ROOT / "santa_and_its_elf.ipynb"))
    ap.add_argument("--extract-portfolio", action="store_true",
                    help="extract embedded portfolio from the notebook into --portfolio")
    ap.add_argument("--no-portfolio", action="store_true", help="ignore portfolio; solve from scratch")
    ap.add_argument("--optimize", action="store_true",
                    help="run rewrite+LNS improvement on portfolio programs")
    ap.add_argument("--limit", type=int, default=None, help="only first N puzzles (subset test)")
    ap.add_argument("--out", default=str(ROOT / "submissions/submission.csv"))
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args(argv)

    puzzles = load_puzzles(args.puzzles)
    if args.limit:
        puzzles = dict(list(puzzles.items())[: args.limit])
        print(f"WARNING: --limit {args.limit} subset; submission will be incomplete", flush=True)

    if args.extract_portfolio:
        programs = extract_embedded_from_notebook(args.notebook)
        Path(args.portfolio).parent.mkdir(parents=True, exist_ok=True)
        save_portfolio(programs, args.portfolio)
        print(f"extracted {len(programs)} embedded programs -> {args.portfolio}", flush=True)

    portfolio = {}
    match = None
    if not args.no_portfolio and Path(args.portfolio).exists():
        portfolio = load_portfolio(args.portfolio)
        match = match_portfolio(puzzles, portfolio)
        print(f"portfolio: {len(portfolio)} entries, matched {len(match.matched)}, "
              f"missing {len(match.missing)}, extra ignored {len(match.extra)}", flush=True)
        if match.extra:
            print(f"  extra (ignored) sample: {match.extra[:5]}", flush=True)
    elif args.no_portfolio:
        print("portfolio disabled (--no-portfolio): solving from scratch", flush=True)

    programs = {}
    invalid_portfolio = []
    t0 = time.time()
    from santa_solver.pool_constructor import poolc_binary, lns_binary
    poolc_binary()
    lns_binary()

    cfg_fallback = SolverConfig(workers=args.workers)
    cfg_optimize = SolverConfig(workers=args.workers, poolc_candidates=(),
                                use_dp=False, rewrite_timeout=8.0, lns_seconds=6.0)
    for pid, puzzle in puzzles.items():
        pd = puzzle.as_dict()
        cand = match.matched.get(pid) if match else None
        if cand is not None:
            ok, msg = validate_program(pd, cand)
            if ok:
                if args.optimize:
                    res = solve_puzzle(puzzle, cfg_optimize, portfolio_prog=cand)
                    cand = res.program
                    programs[pid] = cand
                else:
                    programs[pid] = cand
                continue
            invalid_portfolio.append((pid, msg))
            print(f"  portfolio program for {pid} INVALID ({msg}); from-scratch fallback",
                  flush=True)
        res = solve_puzzle(puzzle, cfg_fallback)
        if res.program is not None:
            programs[pid] = res.program
        else:
            print(f"  ERROR: no valid program for {pid}", flush=True)
    if invalid_portfolio:
        print(f"invalid portfolio entries: {len(invalid_portfolio)}", flush=True)

    missing = [pid for pid in puzzles if pid not in programs]
    if missing:
        print(f"ERROR: {len(missing)} puzzles unsolved: {missing[:5]}", flush=True)
        return 1
    write_submission(args.out, list(puzzles.keys()), programs)
    print(f"wrote {args.out} ({len(programs)} rows) in {time.time() - t0:.1f}s", flush=True)
    if not args.limit:
        check = score_submission(args.out, args.puzzles)
        print(f"independent validation: score={check['score']} invalid={check['invalid']} "
              f"rows={check['rows']}", flush=True)
        return 1 if check["invalid"] else 0
    total = sum(len(p) for p in programs.values())
    print(f"subset score (same puzzles): {total}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

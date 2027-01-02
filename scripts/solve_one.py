#!/usr/bin/env python3
"""Mode C — Single puzzle: solve one puzzle independently, show stages.

Examples:
  python scripts/solve_one.py --id practice_0001
  python scripts/solve_one.py --id practice_0006 --puzzles data/input/practice_puzzles.csv
  python scripts/solve_one.py --id scored_0001 --puzzles data/input/puzzles.csv --quick
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa_solver import load_one, check_program  # noqa: E402
from santa_solver.solver import SolverConfig, solve_puzzle  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--id", required=True, help="puzzle id, e.g. practice_0001")
    ap.add_argument("--puzzles", default=str(ROOT / "data/input/practice_puzzles.csv"))
    ap.add_argument("--quick", action="store_true", help="single poolc candidate only")
    ap.add_argument("--no-dp", action="store_true")
    ap.add_argument("--no-rewrite", action="store_true")
    ap.add_argument("--no-lns", action="store_true")
    ap.add_argument("--show-program", action="store_true")
    ap.add_argument("--out", default=None, help="write program JSON to this file")
    args = ap.parse_args(argv)

    puzzle = load_one(args.puzzles, args.id)
    cfg = SolverConfig.quick() if args.quick else SolverConfig()
    if args.no_dp:
        cfg.use_dp = False
    if args.no_rewrite:
        cfg.rewrite_timeout = 0
    if args.no_lns:
        cfg.lns_seconds = 0

    print(f"puzzle {puzzle.id}: starts={puzzle.start} targets={len(puzzle.targets)} "
          f"need={puzzle.need} limit={puzzle.limit} regs={puzzle.regs} "
          f"family={puzzle.family} tier={puzzle.tier} lower_bound={puzzle.lower_bound}")
    from santa_solver.pool_constructor import poolc_binary, lns_binary
    poolc_binary()
    if cfg.lns_seconds:
        lns_binary()
    t0 = time.time()
    res = solve_puzzle(puzzle, cfg)
    print(f"\nstage lengths (instructions):")
    for stage, length in res.stage_lengths.items():
        print(f"  {stage:22} {length}   ({res.stage_seconds.get(stage, 0)}s)")
    ok, msg = check_program(puzzle.as_dict(), res.program) if res.program else (False, "no program")
    covered = None
    if res.program:
        # target coverage by replay: count targets that ever appear
        R = list(puzzle.start) + [None] * (puzzle.regs - len(puzzle.start))
        seen = set(puzzle.start)
        for op, i, j, d in res.program:
            a, b = R[i], R[j]
            R[d] = {"+": a + b, "-": a - b, "*": a * b, "/": a // b}[op]
            seen.add(R[d])
        covered = f"{len(set(puzzle.targets) & seen)}/{len(set(puzzle.targets))} targets"
    print(f"\nfinal: {len(res.program) if res.program else None} instructions, "
          f"source={res.best_source}, valid={ok} ({msg}), coverage={covered}, "
          f"time={time.time() - t0:.1f}s")
    if args.show_program and res.program:
        print(json.dumps(res.program))
    if args.out and res.program:
        Path(args.out).write_text(json.dumps(res.program), encoding="utf-8")
        print(f"wrote {args.out}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

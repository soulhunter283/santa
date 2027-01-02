#!/usr/bin/env python3
"""Independent from-scratch evaluation (portfolio explicitly disabled).

Uses the shared SolverConfig pipeline via solver.solve_dataset with
portfolio=None, checkpointed per puzzle. Writes per-puzzle stage data
(checkpoint JSONL), an id,program CSV for the solved subset, and a JSON
summary. This is the parallel/checkpointed counterpart of
`run_scored.py --no-portfolio --limit N` (verified equivalent on N=10:
1,938 instructions) with per-stage records retained.

Examples:
  python scripts/eval_from_scratch.py --puzzles data/input/puzzles.csv --limit 50
  python scripts/eval_from_scratch.py --puzzles data/input/practice_puzzles.csv --limit 30
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa_solver import load_puzzles, validate_program  # noqa: E402
from santa_solver.solver import SolverConfig, solve_dataset  # noqa: E402
from santa_solver.submission_writer import write_submission  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--puzzles", required=True)
    ap.add_argument("--limit", type=int, default=None, help="first N puzzles (file order)")
    ap.add_argument("--ids", default=None, help="comma-separated explicit puzzle IDs")
    ap.add_argument("--out", required=True, help="subset submission CSV path")
    ap.add_argument("--checkpoint", required=True)
    ap.add_argument("--summary", required=True)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--quick", action="store_true", help="single poolc candidate only")
    ap.add_argument("--fresh", action="store_true")
    args = ap.parse_args(argv)

    puzzles = load_puzzles(args.puzzles)
    if args.ids:
        wanted = [s.strip() for s in args.ids.split(",") if s.strip()]
        missing = [i for i in wanted if i not in puzzles]
        if missing:
            print(f"ERROR: ids not in dataset: {missing}", flush=True)
            return 2
        puzzles = {i: puzzles[i] for i in wanted}
    elif args.limit:
        puzzles = dict(list(puzzles.items())[: args.limit])

    cfg = SolverConfig.quick() if args.quick else SolverConfig(workers=args.workers)
    from santa_solver.pool_constructor import poolc_binary, lns_binary
    poolc_binary()
    if cfg.lns_seconds:
        lns_binary()
    ckpt = Path(args.checkpoint)
    if args.fresh and ckpt.exists():
        ckpt.unlink()
    print(f"from-scratch evaluation: {len(puzzles)} puzzles, portfolio=None, "
          f"quick={args.quick}", flush=True)
    t0 = time.time()
    results = solve_dataset(puzzles, cfg, portfolio=None,
                            checkpoint_path=str(ckpt),
                            progress=lambda m: print(m, flush=True))
    seconds = time.time() - t0
    valid = {pid: r for pid, r in results.items() if r.valid and r.program is not None}
    bad = []
    for pid, r in valid.items():
        ok, msg = validate_program(puzzles[pid].as_dict(), r.program)
        if not ok:
            bad.append((pid, msg))
    failed = sorted(set(puzzles) - set(valid))
    total = sum(len(r.program) for r in valid.values() if r.program)
    summary = {
        "puzzles_file": args.puzzles,
        "n_requested": len(puzzles),
        "valid": len(valid) - len(bad),
        "invalid_independent_check": bad,
        "failed_no_program": failed,
        "total_instructions": total,
        "avg_instructions": round(total / max(1, len(valid)), 2),
        "runtime_seconds": round(seconds, 1),
        "per_puzzle": {pid: (len(r.program) if r.program else None)
                       for pid, r in sorted(results.items())},
        "stages": {pid: r.stage_lengths for pid, r in sorted(results.items())},
    }
    if not failed and not bad and len(valid) == len(puzzles):
        write_submission(args.out, list(puzzles.keys()),
                         {pid: r.program for pid, r in valid.items()})
        summary["subset_csv"] = args.out
    Path(args.summary).write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in
                      ("n_requested", "valid", "failed_no_program",
                       "invalid_independent_check", "total_instructions",
                       "avg_instructions", "runtime_seconds")}, indent=1), flush=True)
    return 1 if (failed or bad) else 0


if __name__ == "__main__":
    sys.exit(main())

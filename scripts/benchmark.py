#!/usr/bin/env python3
"""Benchmark comparisons on identical puzzles with identical metrics.

Default: prints the practice stage comparison from the recorded reports
  reports/baseline/practice_round1_original_pipeline_report.json
      (original notebook pipeline, from scratch, TEST budgets)
  reports/practice_benchmark.json
      (improved pipeline, from scratch)
Optional live normalized scored comparison (--scored-subset N):
  embedded portfolio vs poolc-from-scratch on the SAME N scored puzzles,
  same metric (emitted instruction count). This replaces any invalid
  cross-dataset comparison (e.g. one puzzle vs a 1000-puzzle total).

Examples:
  python scripts/benchmark.py
  python scripts/benchmark.py --scored-subset 10
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa_solver import load_puzzles, validate_program  # noqa: E402


def practice_table():
    base_path = ROOT / "reports/baseline/practice_round1_original_pipeline_report.json"
    final_path = ROOT / "reports/practice_benchmark.json"
    print("PRACTICE (200 puzzles, from scratch, total instructions; lower is better)")
    if base_path.exists():
        b = json.loads(base_path.read_text())
        st = b["stage_totals_if_applied_separately"]
        print(f"  original poolc only (notebook TEST params) : {st.get('poolc'):,}")
        print(f"  original + rewrite                         : {st.get('rewrite'):,}")
        print(f"  original + rewrite + LNS (TEST budgets)    : {b['score_total_instructions']:,}")
    else:
        print("  baseline report not found:", base_path)
    if final_path.exists():
        f = json.loads(final_path.read_text())
        st = f["stage_totals"]
        print(f"  improved constructor only (best-of cand.)  : {st.get('initial'):,}")
        print(f"  improved + rewrite                         : {st.get('rewrite'):,}")
        print(f"  improved + rewrite + LNS (final pipeline)  : {f['total_instructions_score']:,}")
        print(f"  lower-bound sum                            : {f['lower_bound_sum']:,} "
              f"(final ratio {f['ratio_to_lower_bound']}x)")
    else:
        print("  final practice report not found (run scripts/run_practice.py)")


def scored_subset(n):
    from santa_solver.portfolio_manager import load_portfolio
    from santa_solver.pool_constructor import NOTEBOOK_FULL, run_poolc, poolc_binary
    puzzles = load_puzzles(str(ROOT / "data/input/puzzles.csv"))
    portfolio_path = ROOT / "data/portfolio/scored_portfolio.json.gz"
    if not portfolio_path.exists():
        print("portfolio not found; run: python scripts/run_scored.py --extract-portfolio")
        return
    portfolio = load_portfolio(str(portfolio_path))
    ids = list(puzzles.keys())
    step = max(1, len(ids) // n)
    subset = ids[::step][:n]
    poolc_binary()
    print(f"\nSCORED normalized comparison on {len(subset)} puzzles "
          f"(same puzzles, same metric):")
    tp = te = 0
    for pid in subset:
        p = puzzles[pid]
        pd = p.as_dict()
        emb = portfolio.get(pid)
        t0 = time.time()
        cand = run_poolc(pid, pd, NOTEBOOK_FULL, seed=1)
        ok = cand is not None and validate_program(pd, cand)[0]
        L = len(cand) if ok else None
        E = len(emb) if emb else None
        tp += L or 0
        te += E or 0
        print(f"  {pid}: poolc-from-scratch={L} portfolio={E} "
              f"ratio={round(L / E, 2) if L and E else None} ({time.time() - t0:.1f}s)")
    print(f"  totals: poolc={tp} portfolio={te} ratio={round(tp / te, 3) if te else None}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--scored-subset", type=int, default=0,
                    help="also run live portfolio-vs-poolc comparison on N scored puzzles")
    args = ap.parse_args(argv)
    practice_table()
    if args.scored_subset:
        scored_subset(args.scored_subset)
    return 0


if __name__ == "__main__":
    sys.exit(main())

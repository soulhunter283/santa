#!/usr/bin/env python3
"""Mode A — Practice benchmark: solve all practice puzzles from scratch.

No portfolio is used (practice IDs have none). Pipeline per puzzle:
multi-config poolc + DP constructor -> validator ranking -> rewrite ->
LNS (best-valid-only). Writes a practice submission CSV and a benchmark
report (JSON + Markdown) separating constructor/rewrite/LNS gains.

Examples:
  python scripts/run_practice.py
  python scripts/run_practice.py --limit 20 --quick     # smoke test
  python scripts/run_practice.py --workers 4 --fresh
"""
import argparse
import json
import resource
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from santa_solver import load_puzzles, validate_program  # noqa: E402
from santa_solver.config import load_config, apply_search_config  # noqa: E402
from santa_solver.solver import SolverConfig, solve_dataset  # noqa: E402
from santa_solver.submission_writer import write_submission  # noqa: E402
from santa_solver.validator import score_submission  # noqa: E402


def _rss_mb():
    self_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    child_kb = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    return {"self_mb": round(self_kb / 1024, 1), "max_child_mb": round(child_kb / 1024, 1)}


def build_report(puzzles, results, seconds_total, subset_note=""):
    valid = {pid: r for pid, r in results.items() if r.valid and r.program is not None}
    failed = sorted(set(puzzles) - set(valid))
    lens = [len(r.program) for r in valid.values()]
    score = sum(lens)
    lb_total = sum(p.lower_bound or p.need for p in puzzles.values())
    # stage totals over puzzles where the stage was recorded
    stage_totals = {}
    for stage in ("poolc_notebook", "poolc_w2hub", "poolc_notebook_s7", "dp",
                  "initial", "rewrite", "lns"):
        vals = [r.stage_lengths[stage] for r in results.values()
                if r.stage_lengths.get(stage) is not None]
        stage_totals[stage] = sum(vals) if vals else None
    stage_seconds = defaultdict(float)
    for r in results.values():
        for k, v in r.stage_seconds.items():
            stage_seconds[k] += v
    by_family, by_tier = {}, {}
    for agg, keyfn in ((by_family, lambda p: p.family), (by_tier, lambda p: p.tier)):
        for pid, r in valid.items():
            k = keyfn(puzzles[pid]) or "unknown"
            a = agg.setdefault(k, {"n": 0, "score": 0, "lower_bound": 0})
            a["n"] += 1
            a["score"] += len(r.program)
            a["lower_bound"] += puzzles[pid].lower_bound or puzzles[pid].need
        for a in agg.values():
            a["avg"] = round(a["score"] / a["n"], 2) if a["n"] else 0
            a["overhead_over_lower_bound"] = a["score"] - a["lower_bound"]
    targets_total = sum(len(set(p.targets) - set(p.start)) for p in puzzles.values())
    targets_covered = sum(puzzles[pid].need for pid in valid)
    return {
        "dataset": "practice_puzzles.csv (200 puzzles)" + subset_note,
        "total_puzzles": len(puzzles),
        "solved_valid": len(valid),
        "failed": failed,
        "invalid_programs": sorted(pid for pid, r in results.items()
                                   if r.program is not None and not r.valid),
        "total_instructions_score": score,
        "avg_instructions_per_puzzle": round(score / len(valid), 2) if valid else None,
        "min_instructions": min(lens) if lens else None,
        "max_instructions": max(lens) if lens else None,
        "lower_bound_sum": lb_total,
        "overhead_over_lower_bound": score - lb_total,
        "ratio_to_lower_bound": round(score / lb_total, 3) if lb_total else None,
        "target_coverage": f"{targets_covered}/{targets_total} "
                           f"({100.0 * targets_covered / max(1, targets_total):.2f}%)",
        "stage_totals": stage_totals,
        "stage_seconds_total": {k: round(v, 1) for k, v in sorted(stage_seconds.items())},
        "runtime_seconds": round(seconds_total, 1),
        "peak_rss": _rss_mb(),
        "by_family": by_family,
        "by_design_tier": by_tier,
        "per_puzzle_instructions": {pid: len(r.program) for pid, r in sorted(valid.items())},
        "per_puzzle_stages": {pid: r.stage_lengths for pid, r in sorted(results.items())},
    }


def write_markdown(report, path):
    st = report["stage_totals"]
    lines = [
        "# Practice benchmark (all 200 puzzles, from scratch)",
        "",
        subset_line := f"- solved: {report['solved_valid']}/{report['total_puzzles']} valid, "
                       f"failed: {len(report['failed'])}, invalid: {len(report['invalid_programs'])}",
        f"- **total instructions (practice score): {report['total_instructions_score']:,}**",
        f"- average/puzzle: {report['avg_instructions_per_puzzle']}, "
        f"min {report['min_instructions']}, max {report['max_instructions']}",
        f"- lower-bound sum: {report['lower_bound_sum']:,} "
        f"(ratio {report['ratio_to_lower_bound']}x, overhead {report['overhead_over_lower_bound']:,})",
        f"- target coverage: {report['target_coverage']}",
        f"- runtime: {report['runtime_seconds']}s, peak RSS: {report['peak_rss']}",
        "",
        "## Stage totals (same puzzles, same metric)",
        "",
        "| stage | total instructions |",
        "|---|---:|",
    ]
    for label, key in [("poolc notebook config only", "poolc_notebook"),
                       ("best constructor candidate (initial)", "initial"),
                       ("+ rewrite", "rewrite"),
                       ("+ LNS (final)", "lns")]:
        if st.get(key) is not None:
            lines.append(f"| {label} | {st[key]:,} |")
    lines += ["", "## By family", "", "| family | n | score | lower_bound | overhead | avg |",
              "|---|---:|---:|---:|---:|---:|"]
    for k, a in sorted(report["by_family"].items()):
        lines.append(f"| {k} | {a['n']} | {a['score']:,} | {a['lower_bound']:,} | {a['overhead_over_lower_bound']:,} | {a['avg']} |")
    lines += ["", "## By design tier", "", "| tier | n | score | lower_bound | overhead | avg |",
              "|---|---:|---:|---:|---:|---:|"]
    for k, a in sorted(report["by_design_tier"].items()):
        lines.append(f"| {k} | {a['n']} | {a['score']:,} | {a['lower_bound']:,} | {a['overhead_over_lower_bound']:,} | {a['avg']} |")
    if report["failed"]:
        lines += ["", f"FAILED puzzles: {report['failed']}"]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--puzzles", default=str(ROOT / "data/input/practice_puzzles.csv"))
    ap.add_argument("--out", default=str(ROOT / "submissions/practice_submission.csv"))
    ap.add_argument("--report-dir", default=str(ROOT / "reports"))
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--limit", type=int, default=None, help="solve only the first N puzzles")
    ap.add_argument("--quick", action="store_true", help="single poolc candidate, no DP/rewrite/LNS")
    ap.add_argument("--no-dp", action="store_true")
    ap.add_argument("--no-rewrite", action="store_true")
    ap.add_argument("--no-lns", action="store_true")
    ap.add_argument("--fresh", action="store_true", help="ignore/delete checkpoint")
    args = ap.parse_args(argv)

    cfgdata = {}
    search_cfg = ROOT / "config/search.yaml"
    if search_cfg.exists():
        cfgdata = load_config(str(search_cfg))
    cfg = SolverConfig.quick() if args.quick else SolverConfig()
    apply_search_config(cfg, cfgdata)
    if args.workers:
        cfg.workers = args.workers
    if args.no_dp:
        cfg.use_dp = False
    if args.no_rewrite:
        cfg.rewrite_timeout = 0
    if args.no_lns:
        cfg.lns_seconds = 0

    puzzles = load_puzzles(args.puzzles)
    subset_note = ""
    if args.limit:
        puzzles = dict(list(puzzles.items())[: args.limit])
        subset_note = f" [SUBSET first {args.limit}]"
        print(f"WARNING: --limit {args.limit} subset only; not a full benchmark", flush=True)
    report_dir = Path(args.report_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    ckpt = report_dir / ("practice_checkpoint_subset.jsonl" if args.limit
                         else "practice_checkpoint.jsonl")
    if args.fresh and ckpt.exists():
        ckpt.unlink()

    # build native binaries once (warm, single-threaded) before parallel runs
    from santa_solver.pool_constructor import poolc_binary, lns_binary
    poolc_binary()
    if cfg.lns_seconds:
        lns_binary()

    t0 = time.time()
    results = solve_dataset(puzzles, cfg, checkpoint_path=str(ckpt),
                            progress=lambda m: print(m, flush=True))
    seconds = time.time() - t0

    valid_programs = {pid: r.program for pid, r in results.items() if r.valid}
    failed = [pid for pid in puzzles if pid not in valid_programs]
    if failed:
        print(f"ERROR: {len(failed)} puzzles have no valid program: {failed}", flush=True)
    else:
        write_submission(args.out, list(puzzles.keys()), valid_programs)
        check = score_submission(args.out, args.puzzles)
        print(f"wrote {args.out}: validator score={check['score']} invalid={check['invalid']}",
              flush=True)
        if check["invalid"]:
            print("ERROR: written submission failed independent validation!", flush=True)
            return 1

    report = build_report(puzzles, results, seconds, subset_note)
    suffix = "_subset" if args.limit else ""
    (report_dir / f"practice_benchmark{suffix}.json").write_text(
        json.dumps(report, indent=1), encoding="utf-8")
    write_markdown(report, report_dir / f"practice_benchmark{suffix}.md")
    print(json.dumps({k: report[k] for k in
                      ("solved_valid", "failed", "total_instructions_score",
                       "avg_instructions_per_puzzle", "ratio_to_lower_bound",
                       "stage_totals", "runtime_seconds")}, indent=1), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

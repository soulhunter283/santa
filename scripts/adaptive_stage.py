#!/usr/bin/env python3
"""Staged adaptive experiments: per-arm gain measurement on identical IDs.

Stage A (n=10, stratified) / Stage B (n=50) select puzzles from
reports/adaptive_optimization/puzzle_intelligence.json strata.
Arms are independent branches from the portfolio incumbent (plus one
cumulative rewrite->LNS chain). Every candidate is validated; only
strictly-shorter-than-incumbent results count as gains. Results are
checkpointed JSONL (resumable via --fresh to restart).
"""
import sys, json, time, argparse, random
from concurrent.futures import ThreadPoolExecutor, as_completed
sys.path.insert(0, "src")
from santa_solver import load_puzzles, validate_program
from santa_solver.portfolio_manager import load_portfolio
from santa_solver.pool_constructor import PoolcParams, run_poolc, NOTEBOOK_FULL, SWEEP_W2HUB, poolc_binary
from santa_solver.lns_optimizer import run_lns
from santa_solver.rewrite_optimizer import run_rewrite, run_dp
from santa_solver.native_py.target_guided import improve_target_guided

P = load_puzzles("data/input/puzzles.csv")
PF = load_portfolio("data/portfolio/scored_portfolio.json.gz")
poolc_binary()

def select(stage):
    intel = json.load(open("reports/adaptive_optimization/puzzle_intelligence.json"))
    by = {r["id"]: r for r in intel}
    rng = random.Random(20270101)
    s1 = [r["id"] for r in sorted(intel, key=lambda x: -x["overhead"])[:2]]
    s3 = [r["id"] for r in sorted((r for r in intel if r["need"] <= 10 and r["n"] >= 40),
                                   key=lambda x: -x["ratio"])[:3]]
    mid = [r["id"] for r in intel if 100 <= r["n"] <= 180]
    s2 = rng.sample(mid, 3)
    tiny = [r["id"] for r in sorted((r for r in intel if r["n"] <= 6 and r["need"] >= 2),
                                     key=lambda x: x["n"])[:2]]
    A = list(dict.fromkeys(s1 + s3 + s2 + tiny))
    if stage == "A":
        return A
    # Stage B: A + 40 stratified by len decile (4/decile, seeded)
    dec = [[] for _ in range(10)]
    srt = sorted(intel, key=lambda x: x["n"])
    for i, r in enumerate(srt):
        dec[min(9, i // 100)].append(r["id"])
    B = list(A)
    for d in range(10):
        pool = [x for x in dec[d] if x not in B]
        B += rng.sample(pool, 4)
    if stage == "B":
        return B
    C = list(B)
    for d in range(10):
        pool = [x for x in dec[d] if x not in C]
        C += rng.sample(pool, 5)
    return C

def acc(pd, inc_len, cand):
    if cand is None: return None, False
    ok, _ = validate_program(pd, cand)
    if ok and len(cand) < inc_len: return len(cand), True
    return (len(cand) if ok else None), False

def work(pid, stage):
    pd = P[pid].as_dict(); inc = PF[pid]; L0 = len(inc)
    out = {"id": pid, "incumbent": L0, "need": P[pid].need, "arms": {}, "times": {}}
    def step(name, fn):
        t0 = time.time()
        try: cand = fn()
        except Exception as e: cand = None; out["arms"][name] = {"len": None, "err": repr(e)[:80]}
        else:
            ln, gained = acc(pd, L0, cand)
            out["arms"][name] = {"len": ln, "gain": (L0 - ln) if gained else 0}
        out["times"][name] = round(time.time() - t0, 2)
        return cand
    rw = step("rewrite_default", lambda: run_rewrite(pd, inc, timeout=8.0))
    step("tg5", lambda: improve_target_guided(pd, inc, max_seconds=5.0))
    step("lns6_s1", lambda: run_lns(pid, pd, inc, seconds=6.0, deep=1, seed=1, timeout=16))
    step("lns10_eq08_s3", lambda: run_lns(pid, pd, inc, seconds=10.0, deep=1, eq=0.8, seed=3, timeout=20))
    if stage == "A":
        step("lns20_deep2_s42", lambda: run_lns(pid, pd, inc, seconds=20.0, deep=2, eq=0.3, seed=42, timeout=30))
    for nm, prm, sd in [("poolc_nb_s1", NOTEBOOK_FULL, 1), ("poolc_w2hub_s2", SWEEP_W2HUB, 2),
                        ("poolc_nb_s7", NOTEBOOK_FULL, 7)]:
        step(nm, lambda prm=prm, sd=sd: run_poolc(pid, pd, prm, seed=sd))
    if stage == "A":
        step("poolc_long", lambda: run_poolc(pid, pd, PoolcParams(runs=32, maxms=20000.0), seed=3))
    step("dp", lambda: run_dp(pd, timeout=20.0))
    # cumulative chain: rewrite branch -> LNS
    base = rw if (rw is not None and validate_program(pd, rw)[0] and len(rw) < L0) else inc
    step("chain_rw_lns6", lambda: run_lns(pid, pd, base, seconds=6.0, deep=1, seed=1, timeout=16))
    gains = {k: v.get("gain", 0) for k, v in out["arms"].items()}
    out["best_gain"] = max(gains.values()) if gains else 0
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["A", "B", "C"], required=True)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--fresh", action="store_true")
    args = ap.parse_args()
    ids = select(args.stage)
    outp = f"reports/adaptive_optimization/stage{args.stage}_results.jsonl"
    done = {}
    if args.stage == "C" and not args.fresh:
        try:
            for line in open("reports/adaptive_optimization/stageB_results.jsonl"):
                r = json.loads(line)
                if r["id"] in ids: done[r["id"]] = r
        except FileNotFoundError: pass
    if not args.fresh:
        try:
            for line in open(outp):
                r = json.loads(line); done[r["id"]] = r
        except FileNotFoundError: pass
    todo = [i for i in ids if i not in done]
    print(f"stage {args.stage}: {len(ids)} puzzles, {len(todo)} to run", flush=True)
    fh = open(outp, "a")
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(work, pid, args.stage): pid for pid in todo}
        for fut in as_completed(futs):
            r = fut.result(); fh.write(json.dumps(r) + "\n"); fh.flush()
            print(r["id"], "inc", r["incumbent"], "best_gain", r["best_gain"],
                  {k: v.get("len") for k, v in r["arms"].items()}, flush=True)
    fh.close()
    # summary
    res = {}
    for line in open(outp):
        r = json.loads(line)
        if r["id"] in ids: res[r["id"]] = r
    arms = sorted({k for r in res.values() for k in r["arms"]})
    print(f"\n=== Stage {args.stage} summary (n={len(res)}) ===")
    for a in arms:
        vals = [r["arms"].get(a, {}) for r in res.values()]
        wins = sum(1 for v in vals if v.get("gain", 0) > 0)
        gain = sum(v.get("gain", 0) for v in vals)
        t = sum(r["times"].get(a, 0) for r in res.values())
        print(f"{a:18} wins={wins:3} total_gain={gain:4} avg_time={t/max(1,len(res)):.2f}s")
    print("any-arm wins:", sum(1 for r in res.values() if r["best_gain"] > 0),
          " total best_gain:", sum(r["best_gain"] for r in res.values()))

if __name__ == "__main__":
    main()

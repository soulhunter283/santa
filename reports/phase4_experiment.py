#!/usr/bin/env python3
"""Phase 4 experiment: gain curves of rewrite/LNS arms on PORTFOLIO programs.

Subset: 24 scored puzzles with largest (portfolio_len - need) overhead.
Cumulative arms per puzzle (each step accepted only if validated & shorter):
  A portfolio
  B rewrite with notebook defaults (relink, relink2, target_guided 0.35s)
  C + target_guided with max_seconds=5
  D + LNS 2s seed1
  E + LNS 6s seed7
  F + rewrite defaults again
  H poolc-long from-scratch candidate (runs=32,maxms=20000,seed3) vs A (top-8 only)
"""
import sys, json, time
from concurrent.futures import ThreadPoolExecutor, as_completed
sys.path.insert(0, "src")
sys.path.insert(0, "src/santa_solver/native_py")
from santa_solver import load_puzzles, validate_program
from santa_solver.portfolio_manager import load_portfolio
from santa_solver.pool_constructor import PoolcParams, run_poolc, poolc_binary
from santa_solver.lns_optimizer import run_lns
from santa_solver.native_py.relink import improve
from santa_solver.native_py.relink2 import improve2
from santa_solver.native_py.target_guided import improve_target_guided

P = load_puzzles("data/input/puzzles.csv")
PF = load_portfolio("data/portfolio/scored_portfolio.json.gz")
ranked = sorted(P, key=lambda pid: -(len(PF[pid]) - P[pid].need))
SUB = ranked[:24]
poolc_binary()

def acc(pd, best, cand):
    if cand is None: return best, False
    ok,_ = validate_program(pd, cand)
    if ok and len(cand) < len(best): return cand, True
    return best, False

def rewrite(pd, prog, tg_seconds=None):
    cur = prog
    for fn in (improve, improve2):
        try:
            c = fn(pd, cur)
            if isinstance(c, list) and len(c) <= len(cur): cur = c
        except Exception: pass
    try:
        if tg_seconds is None: c = improve_target_guided(pd, cur)
        else: c = improve_target_guided(pd, cur, max_seconds=tg_seconds)
        if isinstance(c, list) and len(c) <= len(cur): cur = c
    except Exception: pass
    return cur

def work(pid):
    pd = P[pid].as_dict()
    out = {"id": pid, "need": P[pid].need, "lens": {}, "times": {}}
    best = PF[pid]; out["lens"]["A_portfolio"] = len(best)
    def step(name, fn):
        nonlocal best
        t0=time.time(); cand=fn(); dt=time.time()-t0
        best, changed = acc(pd, best, cand)
        out["lens"][name] = len(best); out["times"][name] = round(dt,2); out[name+"_accepted"] = changed
    step("B_rewrite_default", lambda: rewrite(pd, best))
    step("C_tg5", lambda: improve_target_guided(pd, best, max_seconds=5.0))
    step("D_lns2_s1", lambda: run_lns(pid, pd, best, seconds=2.0, seed=1))
    step("E_lns6_s7", lambda: run_lns(pid, pd, best, seconds=6.0, seed=7))
    step("F_rewrite2", lambda: rewrite(pd, best))
    if pid in ranked[:8]:
        t0=time.time()
        cand = run_poolc(pid, pd, PoolcParams(runs=32, maxms=20000.0), seed=3)
        ok = cand is not None and validate_program(pd, cand)[0]
        out["H_poolc_long"] = len(cand) if ok else None
        out["times"]["H_poolc_long"] = round(time.time()-t0,2)
    out["final"] = len(best)
    return out

results = []
with ThreadPoolExecutor(max_workers=2) as ex:
    futs = {ex.submit(work, pid): pid for pid in SUB}
    for fut in as_completed(futs):
        r = fut.result(); results.append(r)
        print(r["id"], r["lens"], r["times"], flush=True)
results.sort(key=lambda r: r["id"])
stages = ["A_portfolio","B_rewrite_default","C_tg5","D_lns2_s1","E_lns6_s7","F_rewrite2"]
print("\n=== stage totals over subset (n=24) ===")
for s in stages:
    print(f"{s:22} {sum(r['lens'][s] for r in results)}")
print("subset portfolio total:", sum(r["lens"]["A_portfolio"] for r in results))
print("subset final total:    ", sum(r["final"] for r in results))
for s in stages[1:]:
    acc_n = sum(1 for r in results if r.get(s+"_accepted"))
    print(f"{s}: accepted on {acc_n}/24, avg time {sum(r['times'][s] for r in results)/24:.2f}s")
json.dump({"subset": SUB, "results": results}, open("reports/phase4_experiment_results.json","w"), indent=1)
print("saved reports/phase4_experiment_results.json")

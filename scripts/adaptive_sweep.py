#!/usr/bin/env python3
"""Stage D: portfolio-wide cheap-arm sweep through CandidatePool.

Arms: rewrite_default, tg5, lns6_s1 (branches from incumbent). Every
candidate validated by CandidatePool; incumbent replaced only by
strictly shorter valid programs. Checkpoint JSONL per puzzle; winning
programs (if any) stored in stageD_winners.json. Resumable.
"""
import sys, json, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
sys.path.insert(0, "src")
from santa_solver import load_puzzles
from santa_solver.portfolio_manager import load_portfolio
from santa_solver.adaptive import CandidatePool, run_arm, overhead_stratum

P = load_puzzles("data/input/puzzles.csv")
PF = load_portfolio("data/portfolio/scored_portfolio.json.gz")
LEDGER = Path("reports/adaptive_optimization/stageD_ledger.jsonl")
WINNERS = Path("reports/adaptive_optimization/stageD_winners.json")
ARMS = ["rewrite_default", "tg5", "lns6_s1"]
intel = {r["id"]: r for r in json.load(open("reports/adaptive_optimization/puzzle_intelligence.json"))}

done = {}
if LEDGER.exists():
    for line in LEDGER.read_text().splitlines():
        if line.strip():
            r = json.loads(line); done[r["id"]] = r
todo = [pid for pid in sorted(P) if pid not in done]
print(f"stage D sweep: {len(todo)} puzzles to run ({len(done)} resumed)", flush=True)
winners = json.loads(WINNERS.read_text()) if WINNERS.exists() else {}

def work(pid):
    pd = P[pid].as_dict()
    pool = CandidatePool(pid, pd, PF[pid], "portfolio")
    for arm in ARMS:
        t0 = time.time()
        try: cand = run_arm(arm, pid, pd, pool.best_prog)
        except Exception: cand = None
        pool.add(arm, cand, runtime=time.time()-t0, config={"arm": arm})
    rec = {"id": pid, "incumbent": len(PF[pid]), "best_len": pool.best_len,
           "best_source": pool.best_source, "gain": pool.gain_vs_initial,
           "stratum": overhead_stratum(intel.get(pid, {})),
           "arms": {r.source: {"len": r.length, "seconds": round(r.runtime,2)} for r in pool.records[1:]}}
    return rec, (pool.best_prog if pool.gain_vs_initial > 0 else None)

t0 = time.time()
with ThreadPoolExecutor(max_workers=2) as ex:
    futs = {ex.submit(work, pid): pid for pid in todo}
    n = 0
    for fut in as_completed(futs):
        rec, wprog = fut.result(); n += 1
        with open(LEDGER, "a") as fh: fh.write(json.dumps(rec) + "\n")
        if wprog is not None:
            winners[rec["id"]] = wprog; WINNERS.write_text(json.dumps(winners))
            print("WINNER", rec["id"], rec["incumbent"], "->", rec["best_len"], rec["best_source"], flush=True)
        if n % 100 == 0:
            print(f"{n}/{len(todo)} done, elapsed {time.time()-t0:.0f}s, wins {len(winners)}", flush=True)
print("SWEEP DONE winners:", len(winners), "total_gain:", sum(len(PF[k])-len(v) for k,v in winners.items()))

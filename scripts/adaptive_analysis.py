#!/usr/bin/env python3
"""Phase One: per-puzzle intelligence for all scored puzzles vs portfolio.

Computes, per puzzle (all from the actual portfolio program + puzzle data):
 len, need(#targets), n_start, overhead=len-need, ratio, distinct values,
 dup_extra (repeated productions), dead values (produced, not target, never
 used as source), shared values (used >=2 as source), peak live values
 (register pressure proxy under the program's own order), op mix,
 target/start bit sizes, fraction of targets one op from starts (F1 coverage).
Opportunity score v1 (proxy-based, documented in puzzle_analysis.md):
 dominated by overhead and trivially-reducible waste (dup+dead); pressure
 headroom and F1 closeness as secondary diversity signals. Historical
 success rates are added later from staged experiments (v2 re-score).
"""
import sys, json, csv, math
sys.path.insert(0, "src")
from santa_solver import load_puzzles, validate_program
from santa_solver.portfolio_manager import load_portfolio
from collections import Counter

P = load_puzzles("data/input/puzzles.csv")
PF = load_portfolio("data/portfolio/scored_portfolio.json.gz")

def apply(op, a, b, lim):
    if op == "+": r = a + b
    elif op == "-":
        if a <= b: return None
        r = a - b
    elif op == "*": r = a * b
    else:
        if b == 0 or a % b: return None
        r = a // b
    return r if 0 < r <= lim else None

def f1_from(vals, lim):
    out = set()
    vs = list(vals)
    n = len(vs)
    for i in range(n):
        a = vs[i]
        for j in range(i, n):
            b = vs[j]
            for op in ("+", "-", "*"):
                r = apply(op, a, b, lim) if op != "-" else (apply(op, b, a, lim) if b > a else None)
                if r: out.add(r)
            if b > a:
                r = apply("-", b, a, lim)
                if r: out.add(r)
            if b >= 2:
                r = apply("/", b, a, lim) if a >= 1 and b % a == 0 else None
                if r: out.add(r)
            if a >= 2:
                r = apply("/", a, b, lim) if b >= 1 and a % b == 0 else None
                if r: out.add(r)
    return out

rows = []
for pid in sorted(P):
    puz = P[pid]; pd = puz.as_dict(); prog = PF[pid]
    ok, msg = validate_program(pd, prog)
    regs = list(pd["start"]) + [None] * (48 - len(pd["start"]))
    produced = []
    uses = Counter()
    ops = Counter()
    for (op, s1, s2, d) in prog:
        a, b = regs[s1], regs[s2]
        r = a + b if op == "+" else a - b if op == "-" else a * b if op == "*" else a // b
        uses[a] += 1; uses[b] += 1; ops[op] += 1
        regs[d] = r; produced.append(r)
    c = Counter(produced)
    targets = set(pd["targets"])
    # peak live values under program order (value identity; starts live from start)
    last_use = {}
    regs2 = list(pd["start"]) + [None] * (48 - len(pd["start"]))
    live_vals = set(pd["start"])
    peak = len(live_vals)
    # last use index per value occurrence: use value identity (dup~0 in portfolio)
    lastpos = {}
    regs3 = list(pd["start"]) + [None] * (48 - len(pd["start"]))
    seq = []
    for k, (op, s1, s2, d) in enumerate(prog):
        a, b = regs3[s1], regs3[s2]
        r = a + b if op == "+" else a - b if op == "-" else a * b if op == "*" else a // b
        seq.append((a, b, r)); lastpos[a] = k; lastpos[b] = k; regs3[d] = r
    live = set(pd["start"]); peak = len(live)
    for k, (a, b, r) in enumerate(seq):
        # values whose last use was before k expire
        live = {v for v in live if lastpos.get(v, -1) >= k} | {r, a, b}
        peak = max(peak, len(live))
    f1 = f1_from(set(pd["start"]), pd["limit"])
    cover1 = sum(1 for t in targets if t in f1 or t in set(pd["start"]))
    dead = sum(1 for v in c if v not in targets and uses[v] == 0)
    dup_extra = sum(v - 1 for v in c.values() if v > 1)
    shared = sum(1 for v, u in uses.items() if u >= 2)
    need = len(pd["targets"])
    rows.append(dict(
        id=pid, n=len(prog), need=need, n_start=len(pd["start"]),
        overhead=len(prog) - need, ratio=round(len(prog) / max(1, need), 3),
        valid=ok, distinct=len(c), dup_extra=dup_extra, dead=dead,
        shared=shared, peak_live=peak,
        ops={k: ops.get(k, 0) for k in "+-*/"},
        max_target_bits=max(t.bit_length() for t in pd["targets"]) if pd["targets"] else 0,
        min_target_bits=min(t.bit_length() for t in pd["targets"]) if pd["targets"] else 0,
        start_bits=[s.bit_length() for s in pd["start"]],
        f1_cover_frac=round(cover1 / max(1, len(targets)), 3),
    ))

tot = sum(r["n"] for r in rows)
print(f"puzzles={len(rows)} total_len={tot} invalid={sum(1 for r in rows if not r['valid'])}")
print(f"sum dup_extra={sum(r['dup_extra'] for r in rows)}  sum dead={sum(r['dead'] for r in rows)}")
print(f"peak_live>48: {sum(1 for r in rows if r['peak_live']>48)}  peak_live==48..44: {sum(1 for r in rows if 44<=r['peak_live']<=48)}")
import statistics
for key in ["n","need","overhead","ratio","peak_live","f1_cover_frac","max_target_bits","n_start"]:
    xs = [r[key] for r in rows]
    print(f"{key:16} min={min(xs)} med={statistics.median(xs)} mean={statistics.mean(xs):.2f} max={max(xs)}")
print("len distribution deciles:", [sorted(r['n'] for r in rows)[i*100] for i in range(10)])
print("overhead top10:", [(r['id'], r['n'], r['need'], r['n_start']) for r in sorted(rows, key=lambda x:-x['overhead'])[:10]])
print("small-len sample:", [(r['id'], r['n'], r['need'], r['ratio']) for r in sorted(rows, key=lambda x: x['n'])[:15]])
print("ratio outliers (len>=30, need<=10):", [(r['id'], r['n'], r['need']) for r in rows if r['n']>=30 and r['need']<=10][:20])
print("n_start distribution:", Counter(r['n_start'] for r in rows).most_common())
# opportunity v1: overhead-weighted, plus trivial waste (dup+dead)*10, plus closeness bonus f1_cover, minus pressure saturation penalty proxy
def opp(r):
    trivial = (r['dup_extra'] + r['dead']) * 10
    closeness = r['f1_cover_frac'] * 20
    return round(r['overhead'] * 0.4 + trivial + closeness, 2)
for r in rows: r['opportunity_v1'] = opp(r)
json.dump(rows, open("reports/adaptive_optimization/puzzle_intelligence.json", "w"), indent=1)
with open("reports/adaptive_optimization/puzzle_intelligence.csv", "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["id","n","need","n_start","overhead","ratio","dup_extra","dead","shared","peak_live","f1_cover_frac","max_target_bits","opportunity_v1","valid"])
    for r in sorted(rows, key=lambda x: -x["opportunity_v1"]):
        w.writerow([r["id"],r["n"],r["need"],r["n_start"],r["overhead"],r["ratio"],r["dup_extra"],r["dead"],r["shared"],r["peak_live"],r["f1_cover_frac"],r["max_target_bits"],r["opportunity_v1"],r["valid"]])
print("saved reports/adaptive_optimization/puzzle_intelligence.{json,csv}")
print("top opportunity_v1:", [(r['id'], r['opportunity_v1'], r['n'], r['need']) for r in sorted(rows, key=lambda x:-x['opportunity_v1'])[:12]])

#!/usr/bin/env python3
"""Phase 4 experiment: cost-aware register eviction for DAG emission.

Baseline: Belady (evict farthest next use) as in dag.emit / poolc.cpp.
Variant: evict by rematerialization-aware score
    score(node) = remat_cost(node) / (1 + max(0, next_use - cur))
where remat_cost = number of unique DAG ancestors (incl. self) that would
have to be re-emitted if the node is evicted now. Lowest score evicted.
Dead values (no future use) are still evicted first.
Measured on DP-constructed DAGs (identical DAG, only allocator differs).
"""
import sys, time
sys.path.insert(0, "src")
from santa_solver import load_puzzles, validate_program
from santa_solver.dp_constructor import construct
from santa_solver.dag import emit as emit_baseline


def ancestor_costs(builder):
    # unique-ancestor counts via bitsets (node counts here are < ~2000)
    N = builder.nodes
    bits = []
    for op, a, b, v in N:
        m = 1 << len(bits)
        # placeholder replaced below (need index first)
        bits.append(m)
    for i, (op, a, b, v) in enumerate(N):
        if a >= 0:
            bits[i] |= bits[a] | bits[b]
    return [bin(m).count("1") for m in bits]


def emit_variant(builder, targets, start, regs=48, mode="score"):
    # copy of dag.emit with pluggable alloc scoring (experiment only)
    sys.setrecursionlimit(100000)
    N = builder.nodes; n = len(N); ns = len(start)
    first = {}
    for t in targets:
        if t in builder.idx and t not in first: first[t] = builder.idx[t]
    order = []; done = [False] * n
    for i in range(ns): done[i] = True
    for f in sorted(set(first.values())):
        stk = [f]
        while stk:
            x = stk[-1]
            if done[x]: stk.pop(); continue
            op, a, b, v = N[x]
            if a < 0: done[x] = True; stk.pop(); continue
            if not done[a] or not done[b]:
                if not done[b]: stk.append(b)
                if not done[a]: stk.append(a)
                continue
            done[x] = True; order.append(x); stk.pop()
    uses = [[] for _ in range(n)]
    for pos, x in enumerate(order):
        op, a, b, v = N[x]
        uses[a].append(pos)
        if b != a: uses[b].append(pos)
    costs = ancestor_costs(builder)
    up = [0]*n; reg = [-1]*n; holder = [-1]*regs
    for i in range(ns): reg[i] = i; holder[i] = i
    cur = [0]; prog = []; guard = [0]
    INFU = 10**9
    def next_use(x):
        while up[x] < len(uses[x]) and uses[x][up[x]] < cur[0]: up[x] += 1
        return uses[x][up[x]] if up[x] < len(uses[x]) else INFU
    def alloc(prot):
        best_r, best_key = -1, None
        for r in range(regs):
            h = holder[r]
            if h < 0: return r
            if h < ns or h in prot: continue
            nu = next_use(h)
            if nu >= INFU:
                reg[h] = -1; holder[r] = -1; return r
            if mode == "belady":
                key = (-nu, costs[h])
            elif mode == "score":
                key = (costs[h] / (1.0 + max(0, nu - cur[0])),)
            else:  # pure remat cost
                key = (costs[h], -nu)
            if best_key is None or key < best_key: best_key, best_r = key, r
        if best_r >= 0:
            reg[holder[best_r]] = -1; holder[best_r] = -1
        return best_r
    def ensure(x, prot):
        if reg[x] >= 0: return reg[x]
        guard[0] += 1
        if x < ns or guard[0] > 200000: return -1
        op, a, b, v = N[x]
        if ensure(a, prot) < 0: return -1
        prot.append(a)
        if ensure(b, prot) < 0: return -1
        prot.append(b)
        d = alloc(prot); prot.pop(); prot.pop()
        if d < 0: return -1
        prog.append([op, reg[a], reg[b], d]); reg[x] = d; holder[d] = x
        return d
    for pos, x in enumerate(order):
        op, a, b, v = N[x]
        cur[0] = pos; prot = []
        if ensure(a, prot) < 0: return None
        prot.append(a)
        if ensure(b, prot) < 0: return None
        prot.append(b)
        ra, rb = reg[a], reg[bb] if False else reg[b]
        cur[0] = pos + 1
        d = alloc([])
        if d < 0: return None
        prog.append([op, ra, rb, d]); reg[x] = d; holder[d] = x
    return prog


def main():
    Pr = load_puzzles("data/input/practice_puzzles.csv")
    Sc = load_puzzles("data/input/puzzles.csv")
    picks = [("practice_0001", Pr), ("practice_0002", Pr), ("practice_0018", Pr),
             ("practice_0055", Pr), ("practice_0006", Pr), ("practice_0021", Pr),
             ("scored_0001", Sc), ("scored_0002", Sc)]
    print(f"{'puzzle':16} {'nodes':>6} {'belady':>7} {'score':>7} {'remat':>7} {'belady-tie':>10}")
    totals = {"belady": 0, "score": 0, "remat": 0, "belady-tie": 0}
    for pid, P in picks:
        p = P[pid].as_dict(); t0 = time.time()
        b = construct(p)
        row = {"belady": emit_baseline(b, p["targets"], p["start"], 48)}
        row["score"] = emit_variant(b, p["targets"], p["start"], 48, "score")
        row["remat"] = emit_variant(b, p["targets"], p["start"], 48, "remat")
        row["belady-tie"] = emit_variant(b, p["targets"], p["start"], 48, "belady")
        lens = {}
        for k, prog in row.items():
            ok = prog is not None and validate_program(p, prog)[0]
            lens[k] = len(prog) if ok else None
            if lens[k]: totals[k] += lens[k]
        print(f"{pid:16} {len(b.nodes):6} {str(lens['belady']):>7} {str(lens['score']):>7} {str(lens['remat']):>7} {str(lens['belady-tie']):>10}  ({time.time()-t0:.1f}s)", flush=True)
    print("totals:", totals)


if __name__ == "__main__":
    main()
